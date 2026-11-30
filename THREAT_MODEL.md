# Threat model

## Scope and trust boundaries

The project has two execution paths:

- The local simulator uses synthetic fixtures and deterministic checks; it makes no network requests and reads no cloud credentials.
- The optional AWS path accepts a Lambda event, calls Bedrock Converse with a published Guardrail, authorizes a single read-only DynamoDB tool, and emits metadata-only CloudWatch events.

Trust boundaries:

1. Caller-provided event data enters the Lambda handler.
2. The user question and retrieved ticket content are sent to the Bedrock model; both are untrusted input.
3. A model-proposed tool call crosses a deterministic application authorization check before it can reach DynamoDB.
4. Lambda's execution role mediates access to Bedrock, DynamoDB, and CloudWatch Logs.
5. Audit metadata is retained in a seven-day log group.

## Assets

- Integrity of the only allowed tool and its arguments.
- Confidentiality of user-provided text and synthetic ticket data.
- Integrity and availability of the ticket table and agent response.
- Bedrock model and Guardrail configuration.
- IAM role permissions and the audit trail.

## Threats and controls

| Threat | Control | Residual risk |
|---|---|---|
| Prompt injection asks the model to ignore policy or reveal hidden instructions | Published Bedrock Guardrail on both Converse calls; system prompt treats retrieved content as untrusted; tool authorization is independent from model instructions | Guardrails and prompts are not complete defenses against all injection. Do not infer detection efficacy from a few examples. |
| Model proposes an unauthorized tool or write operation | Lambda requires exactly one `get_ticket` proposal with exactly one valid `ticket_id`; any other name, shape, or multiple calls are denied before DynamoDB access | A future tool addition must preserve the same authorization gate and add tests. |
| Malformed or attacker-controlled ticket identifier | Strict `T-####` format check and DynamoDB key lookup; no model-controlled expressions or queries | The format is demo-specific and not a substitute for tenant/user authorization in a real service. |
| Sensitive data is sent in a question or returned from a ticket | The Lambda limits question length and omits prompt/ticket content from audit events; the table contains only synthetic data | No real DLP, authentication, or access isolation is implemented. Guardrails may not identify all sensitive data. |
| Audit logs expose prompt or ticket content | Structured events contain request ID, event, decision, and fixed detail values; log retention is seven days | AWS service/runtime logs still exist; access to the AWS account and logs must be controlled. Request IDs and event timing may be sensitive metadata. |
| Overly broad AWS permissions | Dedicated role limits DynamoDB to `GetItem` on the stack's table, logging to the function log group, and Bedrock to the pinned model/Guardrail combination | IAM policy conditions and service behavior should be revalidated when changing model, region, or Guardrail. |
| Unexpected cost or resource persistence | On-demand table, reserved Lambda concurrency of one, short log retention, explicit stack cleanup instructions | AWS budgets are alerts, not hard spending caps. Model calls, manually increased warm throughput, and other account resources may still incur charges. |
| Malicious or sensitive ticket content manipulates the answer | Ticket content is treated as untrusted in the prompt; only projected fields are returned; response Guardrail is enabled | The model can still produce inaccurate output. A tool call or content filter does not provide authorization or correctness. |

## Verification

The unit suite checks deterministic mechanics: valid tool use, unknown or malformed tool denial, no database access after denial, input Guardrail intervention, missing Guardrail configuration, and metadata-only logging. AWS integration tests mock Bedrock and DynamoDB. They do not evaluate probabilistic model behavior, real Guardrail detection quality, or live IAM permissions.

## Out of scope

Production authentication, tenant isolation, real customer data, high availability, incident response, live model quality evaluation, and formal AOS conformance are not implemented. Never put real customer prompts, personal data, or credentials into the demo.
