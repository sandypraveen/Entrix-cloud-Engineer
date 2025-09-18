# Entrix Cloud Engineer Challenge – Serverless Data & CI/CD

This project delivers a fully-serverless architecture on **AWS (eu-west-1)** to:

- Accept **POST** orders via an API and store them in a **database** (with 24h expiry)
- Run a **scheduled data pipeline** that:
  - Calls **Lambda A** until it returns `{"results": true, ...}`
  - Fan-outs each order to **Lambda B**
  - On any **rejected** order or error, sends a **notification** (Slack-like via SNS)
  - Writes successful results to **S3** (`order-results/`)
- Provide a **deployment pipeline** from **GitHub → AWS** using **CodePipeline + CDK Pipelines**
- Provide a simple **GitHub Actions** workflow on pushes/PRs to `master` (typecheck/synth)
- (Optional) surface **pipeline failure notifications** via SNS (Slack-ready)

## 🧱 Architecture

```
┌─────────────┐      POST /status          ┌───────────────┐
│ API Gateway │ ─────────────────────────▶ │  Lambda: POST │
└─────┬───────┘                            └──────┬────────┘
      │                                        PutItem
      │                                    (TTL = 24 hours)
      ▼
┌──────────────┐
│ DynamoDB     │  PK: record_id
│ OrdersTable  │  TTL attribute (e.g. expiresAt = now+24h)
└─────┬────────┘
      │ (separate, scheduled pipeline)
      ▼
┌──────────────────────────────┐         loop until results = true
│ Step Functions (StateMachine)│ ◀─────────────┐
│  - Task: Lambda A            │               │  Wait + Retry (short backoff)
│  - Choice: results?          │               │
│  - Map: status[] → Lambda B  │ ───────────┐  │
│  - Catch: errors → SNS       │            │  │
└──────────┬───────────────────┘            │  │
           │ Succeeds                       │  │
           ▼                                │  │
     ┌───────────┐                          │  │
     │   S3      │  s3://order-results/ ◀──┘  │
     │ results   │                             │
     └───────────┘                             │
                                               │
                         ┌─────────────────────▼─────────────┐
                         │              SNS Topic             │
                         │  (pipeline & LambdaB failure msgs)│
                         └────────────────────────────────────┘
```

**Notes**
- **Lambda A** returns either:
  - `{ "results": false }` → the state machine waits briefly and **re-invokes A**
  - or `{ "results": true, "orders": [{ "order": "accepted" }, ...] }`
- **Lambda B**:
  - **throws** on `"order": "rejected"` → error is caught → **SNS** notification
  - **writes** accepted results to S3 (`order-results/`)
- **DynamoDB TTL** ensures all POSTed data expires **24 hours** after ingestion.

---

## 📁 Repository Layout (relevant bits)

```
infra/
  cdk/
    bin/entrix-challenge-cdk.ts        # app entry: defines stacks/stages
    lib/entrix-core-stack.ts           # API, DB, Lambdas, S3, StepFunctions, SNS
    lib/entrix-cicd-stack.ts           # CodePipeline + CDK Pipelines
    package.json / tsconfig.json
lambdas/
  post/                                # POST Lambda (Python)
  a/                                   # Lambda A (Python)
  b/                                   # Lambda B (Python)
.github/
  workflows/ci.yaml                    # GitHub Actions (build & synth)
README.md                               # (this file)
```

---

## 🚀 Deploying

### Prerequisites
- **Node 20+** and **npm**
- **AWS CLI** configured for account **`<AWS Account>`** and region **`eu-west-1`**
- **CDK v2** (`npx cdk --version`)
- A **CodeStar Connection** to GitHub (manual one-time OAuth). You’ll have an ARN like:
  ```
  arn:aws:codestar-connections:eu-west-1:<AWS Account>:connection/xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx
  ```

### 1) Bootstrap CDK in eu-west-1 (once per account/region)
```bash
export AWS_REGION=eu-west-1
export CDK_NEW_BOOTSTRAP=1
npx cdk bootstrap aws://<AWS Account>/eu-west-1   --cloudformation-execution-policies arn:aws:iam::aws:policy/AdministratorAccess
```
This creates the **CDKToolkit** stack and the required assets bucket
`cdk-hnb659fds-assets-<AWS Account>-eu-west-1`.

### 2) Configure the pipeline stack
The CDK app expects the GitHub repo and connection info. You can pass them via environment variables (used in `bin/entrix-challenge-cdk.ts`):

```bash
export REPO_OWNER="your-github-user-or-org"
export REPO_NAME="your-repo-name"
export BRANCH="master"
export CONNECTION_ARN="arn:aws:codestar-connections:eu-west-1:<AWS Account>:connection/xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx"
```

### 3) Install & build the infra app
```bash
cd infra/cdk
npm ci || npm install
npm run build
```

### 4) Deploy the **pipeline** (CDK Pipelines)
```bash
npx cdk deploy EntrixCicdStack --require-approval never
```
This creates an AWS **CodePipeline** that:
- Pulls from your GitHub repo via the **CodeStar Connection**
- Synthesizes your CDK app in CodeBuild (Node 20)
- Deploys the **Dev** stage (**`Dev-EntrixCoreStack`**)

> On the very first run: you might start one manual execution:
> ```bash
> aws codepipeline start-pipeline-execution --name EntrixPipeline --region eu-west-1
> ```

### 5) Automatic deployments on push to `master`
The pipeline’s **Source** has **Detect changes: true**, so pushes to `master` should trigger executions.


## 🔌 API – POST Orders

**Endpoint (Dev):** exposed via **API Gateway** (stack output).  
**Method:** `POST`  
**Body:** array of items:
```json
[
  { "record_id": "unique_id_1", "parameter_1": "abc", "parameter_2": 4 },
  { "record_id": "unique_id_2", "parameter_1": "def", "parameter_2": 2.1 }
]
```

**Behavior**
- Validates basic fields and persists items to **DynamoDB**.
- Sets a **TTL** attribute so the items expire **after 24 hours** automatically.

---

## ⏱ Data Pipeline – Step Functions

**Schedule:** CloudWatch/EventBridge rule (e.g., every N minutes).  
**Flow:**
1. **Task: Lambda A**  
   - If `{"results": false}` → **Wait** (short delay) and **re-invoke** A.
   - If `{"results": true, "orders":[...]}` → continue.
2. **Map:** For each order, call **Lambda B**.
   - **Rejected** → Lambda B **throws** → caught → **SNS** notification.
   - **Accepted** → write to **S3** (`order-results/`).
3. **Catch (any error)** → **SNS** notification.

**Outputs**
- **S3**: results files under `s3://order-results/…`
- **CloudWatch Logs** for each Lambda
- **SNS** Topic you can hook to AWS Chatbot/Slack (no real Slack integration required for challenge)

---

## 🔐 IAM & Policies

Least-privilege IAM for:
- Lambda execution roles (DynamoDB PutItem, S3 PutObject, Logs)
- Step Functions to invoke Lambdas
- Events → Step Functions trigger
- Pipeline roles (CodePipeline/CodeBuild) to synth/deploy (via bootstrap roles)

## 🧹 Cleanup

```bash
# App resources
npx cdk destroy Dev-EntrixCoreStack --force

# Pipeline
npx cdk destroy EntrixCicdStack --force

# (Optional) Remove bootstrap if this account/region won’t be used for CDK
aws cloudformation delete-stack --stack-name CDKToolkit --region eu-west-1
```

---

## ✅ Challenge Requirements Coverage

- **API Lambda + DB**: POST Lambda behind API Gateway; DynamoDB with **24h TTL** ✅
- **Data pipeline**: Step Functions orchestrating **Lambda A** (loop until ready) → **Lambda B** fan-out; **SNS** on errors; writes to **S3** ✅
- **Serverless**: Lambda, API Gateway, Step Functions, DynamoDB, S3, EventBridge, SNS ✅
- **Deployment pipeline**: **CodePipeline** + **CodeStar Connection** + **CDK Pipelines**; deploys to **Dev** on merges to **master** ✅
- **GitHub Actions**: CI (build & synth); optional job to trigger CodePipeline ✅
- **(Optional) Tests**: Jest tests for CDK constructs (recommended; see suggestions) ✅
- **(Optional) Slack notifications on pipeline failure**: SNS topic + (optional) AWS Chatbot channel configuration ✅
