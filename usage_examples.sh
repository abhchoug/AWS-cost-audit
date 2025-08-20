#!/bin/bash

# AWS Cost Optimization Analyzer - Usage Examples

echo "AWS Cost Optimization Analyzer - Usage Examples"
echo "==============================================="
echo ""

# Check if AWS credentials are configured
echo "1. Checking AWS configuration..."
if command -v aws &> /dev/null; then
    if aws sts get-caller-identity &> /dev/null; then
        echo "✓ AWS credentials are configured"
        ACCOUNT_ID=$(aws sts get-caller-identity --query Account --output text)
        echo "  Account ID: $ACCOUNT_ID"
    else
        echo "⚠ AWS credentials not configured properly"
        echo "  Please run: aws configure"
        echo "  Or set environment variables:"
        echo "    export AWS_ACCESS_KEY_ID=your_key"
        echo "    export AWS_SECRET_ACCESS_KEY=your_secret"
        echo "    export AWS_DEFAULT_REGION=us-east-1"
    fi
else
    echo "⚠ AWS CLI not found. Using environment variables or profiles."
fi

echo ""
echo "2. Usage Examples:"
echo ""

echo "Basic usage (30 days, all regions):"
echo "  python3 main.py"
echo ""

echo "Analyze last 60 days:"
echo "  python3 main.py --days 60"
echo ""

echo "Analyze specific region:"
echo "  python3 main.py --region us-west-2"
echo ""

echo "Custom output directory:"
echo "  python3 main.py --output-dir ./my-reports"
echo ""

echo "Verbose output:"
echo "  python3 main.py --verbose"
echo ""

echo "Combined options:"
echo "  python3 main.py --days 60 --region us-east-1 --verbose"
echo ""

echo "3. Expected Output Files:"
echo "  - HTML Report: reports/aws_cost_optimization_report_YYYYMMDD_HHMMSS.html"
echo "  - JSON Report: reports/aws_cost_analysis_YYYYMMDD_HHMMSS.json"
echo "  - Log File: aws_cost_optimizer.log"
echo ""

echo "4. Required IAM Permissions:"
echo "  The service requires read-only access to:"
echo "  - Cost Explorer (ce:*)"
echo "  - EC2 (ec2:Describe*)"
echo "  - RDS (rds:Describe*)"
echo "  - EKS (eks:List*, eks:Describe*)"
echo "  - ECS (ecs:List*, ecs:Describe*)"
echo "  - CloudWatch (cloudwatch:GetMetricStatistics)"
echo ""

echo "Ready to run! Execute: python3 main.py"
