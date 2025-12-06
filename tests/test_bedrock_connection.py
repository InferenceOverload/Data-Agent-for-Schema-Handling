#!/usr/bin/env python3
"""
Test AWS Bedrock connection and Claude model access.

This script verifies:
1. AWS credentials are configured correctly
2. Bedrock service is accessible
3. Claude Sonnet 4 model can be invoked
"""

import json
import os
import sys
from pathlib import Path

# Add project root to path for imports
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

try:
    import boto3
    from botocore.exceptions import (
        ClientError,
        NoCredentialsError,
        PartialCredentialsError,
        EndpointConnectionError,
    )
except ImportError:
    print("Error: boto3 is not installed.")
    print("Please run: pip install boto3")
    sys.exit(1)


# Configuration
AWS_REGION = os.getenv("AWS_REGION", "us-east-1")
BEDROCK_MODEL_ID = os.getenv(
    "BEDROCK_MODEL_ID",
    "us.anthropic.claude-sonnet-4-20250514-v1:0"
)

# Alternative models to try if primary fails
FALLBACK_MODELS = [
    "anthropic.claude-3-5-sonnet-20241022-v2:0",
    "anthropic.claude-3-5-sonnet-20240620-v1:0",
    "anthropic.claude-3-haiku-20240307-v1:0",
]


def print_header(message: str) -> None:
    """Print a formatted header."""
    print(f"\n{message}")
    print("=" * len(message))


def print_success(message: str) -> None:
    """Print a success message."""
    print(f"   ✓ {message}")


def print_error(message: str) -> None:
    """Print an error message."""
    print(f"   ✗ {message}")


def print_info(message: str) -> None:
    """Print an info message."""
    print(f"   → {message}")


def check_aws_credentials() -> tuple[bool, str]:
    """
    Verify AWS credentials are configured.

    Returns:
        Tuple of (success, account_id or error_message)
    """
    try:
        sts = boto3.client("sts", region_name=AWS_REGION)
        identity = sts.get_caller_identity()
        return True, identity["Account"]
    except NoCredentialsError:
        return False, "No AWS credentials found. Run 'aws configure' to set up."
    except PartialCredentialsError:
        return False, "Incomplete AWS credentials. Check your access key and secret."
    except ClientError as e:
        return False, f"AWS error: {e.response['Error']['Message']}"
    except Exception as e:
        return False, f"Unexpected error: {str(e)}"


def check_bedrock_access() -> tuple[bool, str]:
    """
    Verify Bedrock service is accessible.

    Returns:
        Tuple of (success, message)
    """
    try:
        bedrock = boto3.client("bedrock", region_name=AWS_REGION)
        # List models to verify access
        response = bedrock.list_foundation_models(
            byProvider="Anthropic"
        )
        model_count = len(response.get("modelSummaries", []))
        return True, f"Found {model_count} Anthropic models"
    except ClientError as e:
        error_code = e.response["Error"]["Code"]
        if error_code == "AccessDeniedException":
            return False, "Access denied. Check IAM permissions for Bedrock."
        return False, f"Bedrock error: {e.response['Error']['Message']}"
    except EndpointConnectionError:
        return False, f"Cannot connect to Bedrock in {AWS_REGION}. Check region."
    except Exception as e:
        return False, f"Unexpected error: {str(e)}"


def invoke_claude_model(model_id: str, prompt: str) -> tuple[bool, str]:
    """
    Invoke a Claude model with a prompt.

    Args:
        model_id: The Bedrock model ID
        prompt: The prompt to send

    Returns:
        Tuple of (success, response_text or error_message)
    """
    try:
        bedrock_runtime = boto3.client("bedrock-runtime", region_name=AWS_REGION)

        # Prepare the request body for Claude
        body = json.dumps({
            "anthropic_version": "bedrock-2023-05-31",
            "max_tokens": 100,
            "messages": [
                {
                    "role": "user",
                    "content": prompt
                }
            ]
        })

        # Invoke the model
        response = bedrock_runtime.invoke_model(
            modelId=model_id,
            body=body,
            contentType="application/json",
            accept="application/json"
        )

        # Parse response
        response_body = json.loads(response["body"].read())

        # Extract text from response
        if "content" in response_body and len(response_body["content"]) > 0:
            text = response_body["content"][0].get("text", "")
            return True, text
        else:
            return False, "No content in response"

    except ClientError as e:
        error_code = e.response["Error"]["Code"]
        error_msg = e.response["Error"]["Message"]

        if error_code == "AccessDeniedException":
            return False, f"Access denied to model. Enable access in Bedrock console."
        elif error_code == "ResourceNotFoundException":
            return False, f"Model not found: {model_id}"
        elif error_code == "ValidationException":
            return False, f"Invalid request: {error_msg}"
        elif error_code == "ThrottlingException":
            return False, "Rate limited. Wait and try again."
        else:
            return False, f"Error: {error_code} - {error_msg}"

    except Exception as e:
        return False, f"Unexpected error: {str(e)}"


def run_tests() -> bool:
    """
    Run all Bedrock connection tests.

    Returns:
        True if all tests pass, False otherwise
    """
    print_header("Testing AWS Bedrock Connection")
    all_passed = True

    # Test 1: AWS Credentials
    print("\n1. Checking AWS credentials...")
    success, result = check_aws_credentials()
    if success:
        print_success("AWS credentials configured")
        print_success(f"Account: {result}")
    else:
        print_error(result)
        print_info("Run 'aws configure' to set up credentials")
        print_info("See docs/AWS_SETUP.md for detailed instructions")
        return False

    # Test 2: Bedrock Access
    print("\n2. Checking Bedrock access...")
    success, result = check_bedrock_access()
    if success:
        print_success("Bedrock client created successfully")
        print_success(result)
    else:
        print_error(result)
        print_info("Ensure you have Bedrock permissions in IAM")
        all_passed = False

    # Test 3: Claude Model Invocation
    print("\n3. Testing Claude model invocation...")
    print_info(f"Primary model: {BEDROCK_MODEL_ID}")

    test_prompt = "Say hello in exactly 5 words."
    models_to_try = [BEDROCK_MODEL_ID] + FALLBACK_MODELS
    model_success = False

    for model_id in models_to_try:
        print_info(f"Trying model: {model_id}")
        success, result = invoke_claude_model(model_id, test_prompt)

        if success:
            print_success(f"Model responded successfully!")
            print(f"\n   Prompt: \"{test_prompt}\"")
            print(f"   Response: \"{result.strip()}\"")
            model_success = True
            break
        else:
            print_error(f"Failed: {result}")
            if model_id != models_to_try[-1]:
                print_info("Trying fallback model...")

    if not model_success:
        print_error("All models failed")
        print_info("Enable model access in AWS Bedrock Console:")
        print_info("  1. Go to https://console.aws.amazon.com/bedrock/")
        print_info("  2. Navigate to 'Model access' in sidebar")
        print_info("  3. Request access to Claude models")
        print_info("  4. Wait for 'Access granted' status")
        all_passed = False

    # Summary
    print("\n" + "=" * 40)
    if all_passed and model_success:
        print("All tests passed! Ready to use Strands Agents.")
        print("\nNext steps:")
        print("  1. Copy .env.example to .env")
        print("  2. Run: python src/agent_demo.py")
    else:
        print("Some tests failed. See above for details.")
        print("\nRefer to docs/AWS_SETUP.md for troubleshooting.")

    return all_passed and model_success


def main():
    """Main entry point."""
    print("""
╔══════════════════════════════════════════════════════════════════╗
║           AWS Bedrock Connection Test for Strands Agents         ║
╚══════════════════════════════════════════════════════════════════╝
""")

    print(f"Configuration:")
    print(f"  Region: {AWS_REGION}")
    print(f"  Model:  {BEDROCK_MODEL_ID}")

    success = run_tests()
    sys.exit(0 if success else 1)


if __name__ == "__main__":
    main()
