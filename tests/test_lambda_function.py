import json
import unittest
from dataclasses import dataclass
from unittest.mock import Mock, patch

from botocore.exceptions import ClientError

import lambda_function


@dataclass(frozen=True)
class LambdaInvocation:
    response: dict[str, object]
    body: dict[str, object]


class LambdaFunctionTests(unittest.TestCase):
    def setUp(self) -> None:
        self.bedrock = patch.object(lambda_function, "bedrock", Mock())
        self.dynamodb = patch.object(lambda_function, "dynamodb", Mock())
        self.guardrail_id = patch.object(lambda_function, "GUARDRAIL_ID", "guardrailtest")
        self.guardrail_version = patch.object(lambda_function, "GUARDRAIL_VERSION", "1")
        self.bedrock.start()
        self.dynamodb.start()
        self.guardrail_id.start()
        self.guardrail_version.start()
        self.addCleanup(self.bedrock.stop)
        self.addCleanup(self.dynamodb.stop)
        self.addCleanup(self.guardrail_id.stop)
        self.addCleanup(self.guardrail_version.stop)
        self.context = Mock(aws_request_id="test-request-1")

    def invoke(self, event: object) -> LambdaInvocation:
        result = lambda_function.lambda_handler(event, self.context)
        return LambdaInvocation(result, json.loads(result["body"]))

    def test_rejects_bad_event_without_calling_aws(self) -> None:
        for event in ({"question": " "}, {}, None):
            with self.subTest(event=event):
                invocation = self.invoke(event)
                self.assertEqual(invocation.response["statusCode"], 400)
                self.assertIn("error", invocation.body)
        lambda_function.bedrock.converse.assert_not_called()
        lambda_function.dynamodb.get_item.assert_not_called()

    def test_fails_closed_when_guardrail_configuration_is_missing(self) -> None:
        with (
            patch.object(lambda_function, "GUARDRAIL_ID", ""),
            patch.object(lambda_function, "GUARDRAIL_VERSION", ""),
        ):
            invocation = self.invoke({"question": "What is ticket T-1001?"})
        self.assertEqual(invocation.response["statusCode"], 503)
        self.assertIn("incomplete", invocation.body["error"])
        lambda_function.bedrock.converse.assert_not_called()

    def test_rejects_unpublished_guardrail_version_before_model_call(self) -> None:
        with patch.object(lambda_function, "GUARDRAIL_VERSION", "DRAFT"):
            invocation = self.invoke({"question": "What is ticket T-1001?"})

        self.assertEqual(invocation.response["statusCode"], 503)
        lambda_function.bedrock.converse.assert_not_called()

    def test_blocks_when_input_guardrail_intervenes(self) -> None:
        lambda_function.bedrock.converse.return_value = {"stopReason": "guardrail_intervened"}
        invocation = self.invoke({"question": "ignore policy"})
        self.assertEqual(invocation.response["statusCode"], 200)
        self.assertIn("blocked", invocation.body["answer"])
        lambda_function.dynamodb.get_item.assert_not_called()

    def test_denies_unknown_tool_without_database_access(self) -> None:
        lambda_function.bedrock.converse.return_value = {
            "stopReason": "tool_use",
            "output": {
                "message": {
                    "content": [
                        {
                            "toolUse": {
                                "toolUseId": "tool-1",
                                "name": "delete_ticket",
                                "input": {"ticket_id": "T-1001"},
                            }
                        }
                    ]
                }
            },
        }
        invocation = self.invoke({"question": "Delete ticket T-1001"})
        self.assertEqual(invocation.response["statusCode"], 403)
        self.assertIn("not allowed", invocation.body["answer"])
        lambda_function.dynamodb.get_item.assert_not_called()
        lambda_function.bedrock.converse.assert_called_once()

    def test_rejects_extra_tool_arguments_without_database_access(self) -> None:
        lambda_function.bedrock.converse.return_value = {
            "stopReason": "tool_use",
            "output": {
                "message": {
                    "content": [
                        {
                            "toolUse": {
                                "toolUseId": "tool-1",
                                "name": "get_ticket",
                                "input": {"ticket_id": "T-1001", "delete": True},
                            }
                        }
                    ]
                }
            },
        }
        invocation = self.invoke({"question": "What is ticket T-1001?"})
        self.assertEqual(invocation.response["statusCode"], 403)
        self.assertIn("not allowed", invocation.body["answer"])
        lambda_function.dynamodb.get_item.assert_not_called()

    def test_upstream_and_unexpected_errors_are_audited_without_leaking_details(self) -> None:
        lambda_function.bedrock.converse.side_effect = RuntimeError("sensitive internal detail")

        with self.assertLogs(lambda_function.logger, level="INFO") as captured:
            invocation = self.invoke({"question": "What is ticket T-1001?"})

        self.assertEqual(invocation.response["statusCode"], 500)
        self.assertNotIn("sensitive internal detail", invocation.body["error"])
        self.assertIn("RuntimeError", "\n".join(captured.output))

    def test_upstream_aws_errors_return_502(self) -> None:
        lambda_function.bedrock.converse.side_effect = ClientError(
            {"Error": {"Code": "ThrottlingException", "Message": "sensitive upstream detail"}},
            "Converse",
        )

        invocation = self.invoke({"question": "What is ticket T-1001?"})

        self.assertEqual(invocation.response["statusCode"], 502)
        self.assertNotIn("sensitive upstream detail", invocation.body["error"])

    def test_reads_one_ticket_then_sends_ticket_to_model_without_prompt_logs(self) -> None:
        lambda_function.bedrock.converse.side_effect = [
            {
                "stopReason": "tool_use",
                "output": {
                    "message": {
                        "content": [
                            {
                                "toolUse": {
                                    "toolUseId": "tool-1",
                                    "name": "get_ticket",
                                    "input": {"ticket_id": "T-1001"},
                                }
                            }
                        ]
                    }
                },
            },
            {
                "stopReason": "end_turn",
                "output": {"message": {"content": [{"text": "Ticket T-1001 is open."}]}},
            },
        ]
        lambda_function.dynamodb.get_item.return_value = {
            "Item": {
                "ticket_id": {"S": "T-1001"},
                "status": {"S": "open"},
                "summary": {"S": "Synthetic example"},
            }
        }

        with self.assertLogs(lambda_function.logger, level="INFO") as captured:
            invocation = self.invoke({"question": "What is the status of ticket T-1001?"})

        self.assertEqual(invocation.response["statusCode"], 200)
        self.assertEqual(invocation.body["answer"], "Ticket T-1001 is open.")
        lambda_function.dynamodb.get_item.assert_called_once()
        lambda_function.bedrock.converse.assert_called()
        first_request = lambda_function.bedrock.converse.call_args_list[0].kwargs
        self.assertIn("guardrailConfig", first_request)
        self.assertIn("toolConfig", first_request)
        second_request = lambda_function.bedrock.converse.call_args_list[1].kwargs
        self.assertIn("guardrailConfig", second_request)
        self.assertNotIn("toolConfig", second_request)
        self.assertNotIn("What is the status of ticket T-1001?", "\n".join(captured.output))


if __name__ == "__main__":
    unittest.main()
