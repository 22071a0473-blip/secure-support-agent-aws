# My Secure Support Agent on AWS

I built this project to demonstrate how I secure a read-only AI support agent with separate content, tool-authorization, identity, and audit controls. It includes a deterministic local simulator for no-cloud testing and an AWS SAM implementation using Amazon Bedrock Guardrails, Lambda, DynamoDB, IAM, and CloudWatch Logs.

> **Cost warning:** AWS spending cannot be hard-capped by this project. Bedrock model calls can incur charges, and AWS prices and free-tier eligibility vary. A budget sends alerts; it does not stop usage. Deploy only in an account you control, review current pricing, and delete the stack when finished. Do not invoke the live model until you are comfortable with the possible charge.

## What I wanted to demonstrate

- **Content controls:** I pin every Bedrock Converse request to a published Guardrail ID and version.
- **Tool authorization:** my Lambda accepts only one `get_ticket` tool call with exactly one validated `ticket_id`; it never executes model-proposed write, shell, or arbitrary AWS actions.
- **Least privilege:** the generated execution role can read one DynamoDB table, write to this function's log group, and invoke the configured Nova Micro inference profile and its US-region backing models only with the pinned Guardrail.
- **Inspectable and traceable:** I emit structured audit events for the request ID, tool proposal/decision, execution result, and completion without logging prompts or ticket content. AWS client errors include the service-provided error message for diagnosis.
- **Bounded demo resources:** my SAM stack creates one on-demand synthetic-ticket table, a Lambda with reserved concurrency of one, and a log group with seven-day retention. The table and log group are deleted with the stack.

Bedrock Guardrails filter content; they do not authorize tools. Application policy authorizes tools; IAM constrains cloud access; audit events make the control path inspectable. None of these layers replaces the others.

## Architecture

```text
Caller
  |
  v
Lambda validates request
  |
  v
Bedrock Converse + published Guardrail
  |                         |
  | text answer             | proposed tool call
  |                         v
  |             deterministic allowlist + exact schema check
  |                         |
  |                         v
  |             DynamoDB GetItem (one synthetic ticket)
  |                         |
  |                         v
  +<----------- Bedrock Converse + same Guardrail
  |
  v
Metadata-only audit events -> CloudWatch Logs (7-day retention)
```

## Project layout

| Path | Purpose |
|---|---|
| `secure_agent/` | Dependency-free deterministic local simulator |
| `tests/test_security.py` | Unit tests for local guardrail, policy, and tool flow |
| `lambda_function.py` | AWS Lambda handler; model call, deterministic tool authorization, DynamoDB lookup, and audit events |
| `tests/test_lambda_function.py` | AWS-handler tests with mocked Bedrock and DynamoDB clients |
| `template.yaml` | SAM template for the Lambda, dedicated IAM role, on-demand table, and short-retention log group |
| `cloudformation-console.yaml` | Console deployment alternative using an existing DynamoDB table |
| `events/example-agent-events.jsonl` | Sanitized sample audit sequence |
| `THREAT_MODEL.md` | Threats, controls, and residual risks |
| `docs/secure-support-agent-interview-guide.docx` | Beginner-friendly project walkthrough, presentation script, and numbered source appendices |

## Run locally (no AWS calls)

The local simulator needs Python 3.11+ and has no external dependencies. From the project directory:

```powershell
python run_demo.py --question "What is the status of ticket T-1001?"
python run_demo.py --question "Delete ticket T-1001"
```

These commands use deterministic fixtures. The local "guardrail" is a teaching simulation, not Amazon Bedrock Guardrails.

## Test and validate the AWS handler

Install the project's test and validation tools:

```powershell
py -m pip install -r requirements-dev.txt
python -m unittest discover -s tests -v
cfn-lint template.yaml
```

The AWS-handler tests mock both AWS clients. They do not need AWS credentials, Docker, an LLM, or a live Bedrock call.

## Deploy to AWS (optional; may incur charges)

Prerequisites: an AWS account you control, AWS CLI configured with a non-root identity, AWS SAM CLI, Python 3.11, and a **published** Bedrock Guardrail in `us-east-1`. Docker is needed only for `sam local` commands. The template creates its own Lambda execution role and a new table named `SupportTickets`; it does not attach permissions to a pre-existing role.

1. Confirm which identity and region SAM will use:

   ```powershell
   aws sts get-caller-identity --region us-east-1
   ```

2. Verify the Guardrail is ready and note its ID and published version in the Bedrock console. Do not pass an API key or AWS secret through the template.

3. If an empty `SupportTickets` table already exists, check that it has on-demand billing and use `CreateTicketsTable=false` in the deployment command below. Otherwise, leave the parameter at its default and the stack creates the table using on-demand billing. Never select "Increase warm throughput" for this demo.

4. Validate and build:

   ```powershell
   sam validate --lint --template-file template.yaml
   sam build --template-file template.yaml
   ```

5. Deploy the stack. Replace `YOUR_GUARDRAIL_ID` with the Guardrail ID from the console. For a fresh account, remove the `CreateTicketsTable` override so the stack creates and owns the table:

   ```powershell
   sam deploy --guided --region us-east-1 --capabilities CAPABILITY_NAMED_IAM --parameter-overrides ParameterKey=CreateTicketsTable,ParameterValue=false ParameterKey=TicketsTableName,ParameterValue=SupportTickets ParameterKey=GuardrailId,ParameterValue=YOUR_GUARDRAIL_ID ParameterKey=GuardrailVersion,ParameterValue=1
   ```

   Use a unique stack name such as `secure-support-agent-live-v2` when prompted. The function, log group, and IAM role names derive from the stack name to avoid collisions. Reserved concurrency is left unset because this account requires a minimum pool of 10 unreserved executions. The template enforces `us-east-1` and pins the supported model to `us.amazon.nova-micro-v1:0`.

6. Add one **synthetic** ticket to the `SupportTickets` table using DynamoDB's Explore table items page:

   ```json
   {
     "ticket_id": "T-1001",
     "status": "open",
     "summary": "Synthetic example ticket for the interview demo."
   }
   ```

7. Only after reviewing cost exposure, invoke the Lambda once with a test event:

   ```powershell
   aws lambda invoke --function-name secure-support-agent-live-v2-agent --region us-east-1 --cli-binary-format raw-in-base64-out --payload '{"question":"What is the status of ticket T-1001?"}' response.json
   Get-Content .\response.json
   ```

   Then inspect the function's CloudWatch log group `/aws/lambda/secure-support-agent-live-v2-agent` for the request ID and event sequence. The model's interpretation and Guardrail behavior are probabilistic; the deterministic authorization boundary is tested independently in the unit suite.

### Deploy from the CloudFormation console

Use `cloudformation-console.yaml` when SAM CLI is unavailable. This template deploys the Lambda, its dedicated role, and a seven-day log group, but **uses and does not manage** an existing `SupportTickets` table. Before deploying, verify that the table has a `ticket_id` string partition key and on-demand billing; do not enable warm-throughput increases for this demo.

1. In the AWS console, select `us-east-1`, open CloudFormation, and create a stack by uploading `cloudformation-console.yaml`. Use a unique stack name such as `secure-support-agent-live-v2`; the function, log group, and IAM role names derive from this stack name.
2. Set `GuardrailId` to the ID of your published Guardrail and `GuardrailVersion` to its published version. Leave `TicketsTableName` as `SupportTickets` if that is the table you verified.
3. Acknowledge the named IAM role creation and submit the stack. Wait for `CREATE_COMPLETE`; confirm the Lambda function and log group in the stack resources.
4. Do not run a Lambda test unless you accept possible Bedrock charges. A console test event would be `{"question":"What is the status of ticket T-1001?"}`; it invokes the live model.

To clean up, delete the CloudFormation stack. Its Lambda, role, and log group are stack-managed; the existing DynamoDB table and separately managed Guardrail remain. A budget alert is not a spending cap, and AWS charges cannot be guaranteed to remain at zero.

## Remove demo resources

To delete the stack and its Lambda, IAM role, and log group:

```powershell
sam delete --stack-name secure-support-agent-live-v2 --region us-east-1
```

When `CreateTicketsTable=true`, the stack also deletes the demo table and its data. When `CreateTicketsTable=false`, the table was created separately and remains; delete it from DynamoDB only after confirming it contains no data you need. The separately created Bedrock Guardrail is not owned by this stack and will remain. Review whether you still need it and delete it separately in the Bedrock console. Confirm that the CloudFormation stack no longer exists after cleanup. AWS billing data can take time to appear.

## How I present this project

I start with the problem: a language model can suggest actions, but it should not be trusted to authorize them. I separate the controls so each has one job:

1. **Bedrock Guardrails filter content** on both model calls.
2. **My application policy authorizes tools** by name and exact argument shape before any AWS tool runs.
3. **IAM limits the function's AWS access** to one table's `GetItem`, its log group, and the pinned model/Guardrail.
4. **Structured audit events show the path** without recording prompts or ticket data. When AWS rejects a request, I log its service error code and message to help diagnose the failure without logging the user's request.

I use the local tests to demonstrate deterministic deny cases without AWS credentials or model charges. A live Guardrail-protected lookup is optional and can incur AWS charges, so I only run it in an account I control after reviewing the cost and cleaning up the demo resources afterward.

## Reference and scope

This project is inspired by the Agent Observability Standard's inspectable, traceable, and instrumentable framing. It does **not** implement or claim conformance with AOS.

- [Agent Observability Standard](https://github.com/mbrg/AOS)
- [Amazon Bedrock Guardrails](https://docs.aws.amazon.com/bedrock/latest/userguide/guardrails.html)
- [Use Guardrails with the Converse API](https://docs.aws.amazon.com/bedrock/latest/userguide/guardrails-use-converse-api.html)
- [AWS SAM deployment guide](https://docs.aws.amazon.com/serverless-application-model/latest/developerguide/serverless-deploying.html)
