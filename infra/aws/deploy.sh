#!/usr/bin/env bash
# Deploy AUGUS to your AWS account (EC2 + CloudFront) with one command.
# Usage: ./infra/aws/deploy.sh https://github.com/you/augus.git [region] [owner/repo]
set -euo pipefail
REPO_URL="${1:?usage: deploy.sh <public repo url> [region] [owner/repo]}"
REGION="${2:-us-east-1}"
GITHUB_REPOSITORY="${3:-}"
STACK="${STACK_NAME:-augus}"
DIR="$(cd "$(dirname "$0")" && pwd)"

aws sts get-caller-identity --region "$REGION" >/dev/null
PREFIX_LIST=$(aws ec2 describe-managed-prefix-lists --region "$REGION" \
  --filters "Name=prefix-list-name,Values=com.amazonaws.global.cloudfront.origin-facing" \
  --query "PrefixLists[0].PrefixListId" --output text)
SECRET=$(aws ssm get-parameter --region "$REGION" --name /augus/origin-verify-secret --query Parameter.Value --output text 2>/dev/null || openssl rand -hex 32)

OIDC=false
if [ -n "$GITHUB_REPOSITORY" ] && [ -z "$(aws iam list-open-id-connect-providers --query "OpenIDConnectProviderList[?contains(Arn, 'token.actions.githubusercontent.com')].Arn" --output text)" ]; then
  OIDC=true
fi

aws cloudformation deploy --region "$REGION" --stack-name "$STACK" \
  --template-file "$DIR/augus.yml" --capabilities CAPABILITY_IAM \
  --parameter-overrides RepoUrl="$REPO_URL" OriginVerifySecret="$SECRET" CloudFrontPrefixListId="$PREFIX_LIST" \
    GeminiApiKey="${GEMINI_API_KEY:-}" GitHubRepository="$GITHUB_REPOSITORY" CreateGitHubOidcProvider="$OIDC" \
    WhisperModel="${WHISPER_MODEL:-base.en}" InstanceType="${INSTANCE_TYPE:-m7i-flex.large}"

aws cloudformation describe-stacks --region "$REGION" --stack-name "$STACK" \
  --query "Stacks[0].Outputs[].[OutputKey,OutputValue]" --output table
