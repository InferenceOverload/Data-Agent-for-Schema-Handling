# AWS Bedrock Setup Guide

This guide walks you through setting up AWS credentials and enabling Amazon Bedrock model access for the DE Agent using Strands Agents SDK.

---

## Prerequisites

- AWS Account with permissions to:
  - Access Amazon Bedrock
  - Create IAM users/access keys
- Python 3.10+ installed
- Virtual environment activated

---

## Quick Setup

If you're already familiar with AWS, here's the quick path:

```bash
# 1. Configure AWS CLI
aws configure
# Enter: Access Key, Secret Key, Region: us-east-1

# 2. Enable Bedrock model access in AWS Console
# Go to: Bedrock Console → Model access → Request access to Claude models

# 3. Verify setup
aws sts get-caller-identity
python tests/test_bedrock_connection.py

# 4. Start the application
python start.py
```

---

## Step 1: Install AWS CLI

### Check if AWS CLI is Installed

```bash
aws --version
```

If installed, you'll see output like:
```
aws-cli/2.28.19 Python/3.13.7 Darwin/24.6.0 source/arm64
```

### Install AWS CLI (if needed)

**macOS (Homebrew):**
```bash
brew install awscli
```

**macOS (Official Installer):**
```bash
curl "https://awscli.amazonaws.com/AWSCLIV2.pkg" -o "AWSCLIV2.pkg"
sudo installer -pkg AWSCLIV2.pkg -target /
rm AWSCLIV2.pkg
```

**Linux:**
```bash
curl "https://awscli.amazonaws.com/awscli-exe-linux-x86_64.zip" -o "awscliv2.zip"
unzip awscliv2.zip
sudo ./aws/install
rm -rf awscliv2.zip aws
```

**Windows (PowerShell as Admin):**
```powershell
msiexec.exe /i https://awscli.amazonaws.com/AWSCLIV2.msi
```

Verify installation:
```bash
aws --version
```

---

## Step 2: Create AWS Access Keys

1. Go to [AWS IAM Console](https://console.aws.amazon.com/iam/)

2. In the left sidebar, click **Users**

3. Click **Create user** (or select existing user)

4. User name: `de-agent-demo` (or your preferred name)

5. Click **Next**, then attach policies:
   - `AmazonBedrockFullAccess` (for Bedrock access)
   - Or create a custom policy with minimal permissions (see below)

6. Click **Next**, then **Create user**

7. Select the user, go to **Security credentials** tab

8. Under **Access keys**, click **Create access key**

9. Select **Command Line Interface (CLI)**

10. Check the confirmation box and click **Next**

11. **IMPORTANT:** Copy both:
    - Access key ID (e.g., `AKIAIOSFODNN7EXAMPLE`)
    - Secret access key (e.g., `wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY`)

> **Warning:** The secret access key is only shown once. Save it securely!

### Minimal IAM Policy for Bedrock

If you prefer minimal permissions, create a custom policy:

```json
{
    "Version": "2012-10-17",
    "Statement": [
        {
            "Sid": "BedrockInvokeModel",
            "Effect": "Allow",
            "Action": [
                "bedrock:InvokeModel",
                "bedrock:InvokeModelWithResponseStream"
            ],
            "Resource": [
                "arn:aws:bedrock:us-east-1::foundation-model/anthropic.claude-*",
                "arn:aws:bedrock:us-east-1::foundation-model/us.anthropic.claude-*"
            ]
        },
        {
            "Sid": "BedrockListModels",
            "Effect": "Allow",
            "Action": [
                "bedrock:ListFoundationModels",
                "bedrock:GetFoundationModel"
            ],
            "Resource": "*"
        }
    ]
}
```

---

## Step 3: Configure AWS Credentials

Run the AWS configure command:

```bash
aws configure
```

Enter the following when prompted:

```
AWS Access Key ID [None]: YOUR_ACCESS_KEY_ID
AWS Secret Access Key [None]: YOUR_SECRET_ACCESS_KEY
Default region name [None]: us-east-1
Default output format [None]: json
```

This creates two files:
- `~/.aws/credentials` - Your access keys
- `~/.aws/config` - Region and output settings

### Verify Configuration

```bash
aws sts get-caller-identity
```

Expected output:
```json
{
    "UserId": "AIDAEXAMPLEID",
    "Account": "123456789012",
    "Arn": "arn:aws:iam::123456789012:user/de-agent-demo"
}
```

---

## Step 4: Enable Bedrock Model Access

Amazon Bedrock requires you to explicitly request access to foundation models.

1. Go to [Amazon Bedrock Console](https://console.aws.amazon.com/bedrock/)

2. Make sure you're in **us-east-1** (N. Virginia) region (top-right dropdown)

3. In the left sidebar, click **Model access** (under "Bedrock configurations")

4. Click **Modify model access** button

5. Find and check the following models:
   - **Anthropic**
     - `Claude 4 Sonnet` (us.anthropic.claude-sonnet-4-20250514-v1:0)
     - `Claude 3.5 Sonnet` (optional backup)
     - `Claude 3 Haiku` (optional, for cost-effective testing)

6. Click **Next**, review, then **Submit**

7. Wait for status to change from "In Progress" to **"Access granted"**
   - Usually instant for Claude models
   - Some models may require manual approval

### Verify Model Access

```bash
aws bedrock list-foundation-models \
    --region us-east-1 \
    --query "modelSummaries[?contains(modelId, 'claude')].{Id:modelId,Name:modelName}" \
    --output table
```

Expected output includes Claude models you have access to.

---

## Step 5: Test the Connection

### Install Dependencies

```bash
# Activate virtual environment
source venv/bin/activate  # or: venv\Scripts\activate on Windows

# Install boto3 if not already installed
pip install boto3
```

### Run the Test Script

```bash
python tests/test_bedrock_connection.py
```

Expected output:
```
Testing AWS Bedrock Connection
==============================

1. Checking AWS credentials...
   ✓ AWS credentials configured
   ✓ Account: 123456789012

2. Checking Bedrock access...
   ✓ Bedrock client created successfully

3. Testing Claude Sonnet 4 model...
   Model ID: us.anthropic.claude-sonnet-4-20250514-v1:0

   Response: Hello, I am Claude here!

   ✓ Bedrock connection successful!

==============================
All tests passed! Ready to use Strands Agents.
```

---

## Step 6: Configure Environment Variables

Copy the example environment file:

```bash
cp .env.example .env
```

Edit `.env` with your settings:

```bash
# AWS Configuration
AWS_REGION=us-east-1
AWS_PROFILE=default

# Bedrock Model Configuration
BEDROCK_MODEL_ID=us.anthropic.claude-sonnet-4-20250514-v1:0

# Optional: Alternative models
# BEDROCK_MODEL_ID=anthropic.claude-3-5-sonnet-20241022-v2:0
# BEDROCK_MODEL_ID=anthropic.claude-3-haiku-20240307-v1:0
```

---

## Step 7: Start the Application

Once AWS is configured, start the DE Agent:

```bash
python start.py
```

This will:
1. Start the FastAPI backend on port 8000
2. Start the Streamlit UI on port 8501
3. Open your browser to the Web UI

---

## Troubleshooting

### Error: "Could not connect to the endpoint URL"

**Cause:** Wrong region or network issue

**Fix:**
```bash
# Verify region
aws configure get region
# Should output: us-east-1

# If wrong, reconfigure
aws configure set region us-east-1
```

### Error: "AccessDeniedException"

**Cause:** Model access not enabled or IAM permissions missing

**Fix:**
1. Go to Bedrock Console → Model access
2. Verify Claude models show "Access granted"
3. If not, request access and wait for approval

### Error: "InvalidSignatureException"

**Cause:** Incorrect or expired credentials

**Fix:**
```bash
# Check current credentials
aws sts get-caller-identity

# If error, reconfigure
aws configure
```

### Error: "ResourceNotFoundException: Could not resolve the foundation model"

**Cause:** Model ID is incorrect or not available in your region

**Fix:**
```bash
# List available Claude models
aws bedrock list-foundation-models \
    --region us-east-1 \
    --query "modelSummaries[?contains(modelId, 'claude')].modelId" \
    --output text

# Use one of the listed model IDs
```

### Error: "ThrottlingException"

**Cause:** Too many requests or quota exceeded

**Fix:**
- Wait a few seconds and retry
- Request quota increase in AWS Service Quotas console
- Use a smaller/faster model for testing (Claude 3 Haiku)

---

## Available Claude Models in Bedrock (us-east-1)

| Model | Model ID | Use Case |
|-------|----------|----------|
| Claude 4 Sonnet | `us.anthropic.claude-sonnet-4-20250514-v1:0` | Best for complex reasoning |
| Claude 3.5 Sonnet v2 | `anthropic.claude-3-5-sonnet-20241022-v2:0` | Balanced performance |
| Claude 3.5 Sonnet | `anthropic.claude-3-5-sonnet-20240620-v1:0` | Previous version |
| Claude 3 Haiku | `anthropic.claude-3-haiku-20240307-v1:0` | Fast, cost-effective |

---

## Security Best Practices

1. **Never commit credentials to git**
   - `.env` is in `.gitignore`
   - Use environment variables or AWS profiles

2. **Use least-privilege IAM policies**
   - Only grant `bedrock:InvokeModel` permission
   - Restrict to specific model ARNs

3. **Rotate access keys regularly**
   - AWS recommends every 90 days
   - Deactivate old keys before deleting

4. **Use IAM roles for production**
   - EC2 instance roles
   - Lambda execution roles
   - No hardcoded credentials

5. **Enable CloudTrail logging**
   - Track who calls which models
   - Detect unauthorized access

---

## Next Steps

Once setup is complete:

1. Start the Web UI:
   ```bash
   python start.py
   ```

2. Open your browser to http://localhost:8501

3. Upload a mapping document or use the sample file

4. Review the [README](../README.md) for detailed usage instructions

---

## Related Documentation

- [AWS Bedrock User Guide](https://docs.aws.amazon.com/bedrock/latest/userguide/)
- [Strands Agents SDK](https://strandsagents.com/)
- [Boto3 Bedrock Client](https://boto3.amazonaws.com/v1/documentation/api/latest/reference/services/bedrock-runtime.html)
- [Architecture Documentation](./ARCHITECTURE.md)
