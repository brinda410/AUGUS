<#
.SYNOPSIS
  Deploy AUGUS to your AWS account (EC2 + CloudFront) with one command.

.DESCRIPTION
  Needs the AWS CLI v2, signed in (`aws configure` or `aws login`), and this repository pushed
  to a public GitHub URL. Creates or updates the CloudFormation stack "augus" and prints the
  HTTPS address. Takes about 15 minutes the first time (the instance builds the Docker image).

.EXAMPLE
  ./infra/aws/deploy.ps1 -RepoUrl https://github.com/you/augus.git -Region ap-south-1
#>
param(
  [Parameter(Mandatory = $true)][string]$RepoUrl,
  [string]$Region = "us-east-1",
  [string]$Branch = "main",
  [string]$InstanceType = "m7i-flex.large",
  [string]$WhisperModel = "base.en",
  [string]$GitHubRepository = "",
  [string]$StackName = "augus"
)
$ErrorActionPreference = "Stop"

if (-not (Get-Command aws -ErrorAction SilentlyContinue)) { throw "Install the AWS CLI v2 first: https://aws.amazon.com/cli/" }
aws sts get-caller-identity --region $Region | Out-Null

$prefixList = aws ec2 describe-managed-prefix-lists --region $Region `
  --filters "Name=prefix-list-name,Values=com.amazonaws.global.cloudfront.origin-facing" `
  --query "PrefixLists[0].PrefixListId" --output text
if (-not $prefixList -or $prefixList -eq "None") { throw "CloudFront prefix list not found in $Region." }

# Reuse the existing origin secret on updates, otherwise generate one
$secret = aws ssm get-parameter --region $Region --name /augus/origin-verify-secret --query Parameter.Value --output text 2>$null
if (-not $secret -or $LASTEXITCODE -ne 0) {
  $bytes = New-Object byte[] 32
  [System.Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($bytes)
  $secret = -join ($bytes | ForEach-Object { $_.ToString("x2") })
}

$oidc = "false"
if ($GitHubRepository) {
  $existing = aws iam list-open-id-connect-providers --query "OpenIDConnectProviderList[?contains(Arn, 'token.actions.githubusercontent.com')].Arn" --output text
  if (-not $existing) { $oidc = "true" }
}

$gemini = $env:GEMINI_API_KEY
Write-Host "Deploying stack '$StackName' to $Region ..."
aws cloudformation deploy --region $Region --stack-name $StackName `
  --template-file "$PSScriptRoot/augus.yml" --capabilities CAPABILITY_IAM `
  --parameter-overrides `
    "RepoUrl=$RepoUrl" "Branch=$Branch" "InstanceType=$InstanceType" "WhisperModel=$WhisperModel" `
    "OriginVerifySecret=$secret" "CloudFrontPrefixListId=$prefixList" "GeminiApiKey=$gemini" `
    "GitHubRepository=$GitHubRepository" "CreateGitHubOidcProvider=$oidc"

aws cloudformation describe-stacks --region $Region --stack-name $StackName `
  --query "Stacks[0].Outputs[].[OutputKey,OutputValue]" --output table
