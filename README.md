# AWS Cost Optimization Analyzer

A comprehensive AWS cost optimization service that audits your AWS account to identify cost savings opportunities across EC2, RDS, EKS, ECS, and other services.

## Features

- **Multi-Service Analysis**: Analyzes EC2, RDS, EKS, ECS resources for underutilization
- **Cost Analysis**: Identifies top cost drivers and provides cost breakdown by service
- **Utilization Monitoring**: Tracks CPU, memory, and I/O utilization across services
- **HTML Reports**: Generates beautiful, interactive HTML reports with charts and visualizations
- **JSON Reports**: Provides structured data output for programmatic access
- **Recommendations Engine**: Offers specific cost optimization recommendations
- **Multi-Region Support**: Analyzes resources across all AWS regions
- **Flexible Configuration**: Supports AWS credentials via environment variables or profiles

## Installation

1. **Clone or download the project files**

2. **Install Python dependencies:**
   ```bash
   pip install -r requirements.txt
   ```

3. **Configure AWS credentials** (choose one method):

   **Option A: Environment Variables**
   ```bash
   export AWS_ACCESS_KEY_ID=your_access_key
   export AWS_SECRET_ACCESS_KEY=your_secret_key
   export AWS_DEFAULT_REGION=us-east-1
   ```

   **Option B: AWS Profile**
   ```bash
   export AWS_PROFILE=your-profile-name
   ```

   **Option C: Copy and configure .env file**
   ```bash
   cp .env.example .env
   # Edit .env file with your AWS credentials
   ```

## Usage

### Basic Usage

Run analysis with default settings (30 days, us-gov-east-1 region):
```bash
python main.py
```

### Advanced Usage

**Specify custom region:**
```bash
python main.py --region us-west-2
```

**For AWS GovCloud environments:**
```bash
python main.py --region us-gov-east-1
```

> **Note**: The analyzer defaults to `us-gov-east-1` region to support AWS GovCloud environments. See [REGION_CONFIGURATION.md](REGION_CONFIGURATION.md) for detailed region configuration options.

### Advanced Usage

```bash
# Analyze last 60 days
python main.py --days 60

# Analyze specific region only
python main.py --region us-west-2

# Custom output directory
python main.py --output-dir /path/to/reports

# Verbose logging
python main.py --verbose

# Combined options
python main.py --days 60 --region us-east-1 --output-dir ./custom-reports --verbose
```

### Command Line Options

- `--days`: Number of days for analysis (default: 30)
- `--region`: Specific AWS region to analyze (default: all regions)
- `--output-dir`: Output directory for reports (default: reports)
- `--verbose`: Enable detailed logging
- `--help`: Show help message

## Output

The analyzer generates two types of reports:

### 1. HTML Report
- Interactive web report with charts and visualizations
- Resource utilization metrics
- Cost optimization recommendations
- Service-by-service breakdown
- Located at: `reports/aws_cost_optimization_report_YYYYMMDD_HHMMSS.html`

### 2. JSON Report
- Structured data for programmatic access
- Complete analysis results
- Located at: `reports/aws_cost_analysis_YYYYMMDD_HHMMSS.json`

## Services Analyzed

### EC2 (Elastic Compute Cloud)
- **Instances**: CPU utilization, network activity, instance types
- **EBS Volumes**: I/O operations, unattached volumes, volume types
- **Recommendations**: Rightsizing, instance type upgrades, volume optimization

### RDS (Relational Database Service)
- **Instances**: CPU utilization, connection counts, I/O operations
- **Aurora Clusters**: Multi-AZ usage, read replica optimization
- **Recommendations**: Instance sizing, storage optimization, Multi-AZ assessment

### EKS (Elastic Kubernetes Service)
- **Clusters**: Node utilization, scaling configuration
- **Node Groups**: Instance types, capacity settings
- **Recommendations**: Node optimization, autoscaling tuning

### ECS (Elastic Container Service)
- **Clusters**: Task utilization, container instance optimization
- **Services**: CPU/memory utilization, scaling policies
- **Recommendations**: Task rightsizing, cluster consolidation

## Cost Optimization Recommendations

The analyzer provides three levels of optimization potential:

- **High Priority**: Immediate cost savings opportunities (>30% potential savings)
- **Medium Priority**: Moderate optimization opportunities (10-30% potential savings)
- **Low Priority**: Fine-tuning opportunities (<10% potential savings)

Common recommendations include:
- Rightsizing over-provisioned instances
- Removing unused resources
- Upgrading to newer generation instance types
- Optimizing storage types
- Implementing autoscaling
- Using Spot instances where appropriate
- Consolidating underutilized resources

## Requirements

- Python 3.7+
- AWS CLI configured or valid AWS credentials
- Required IAM permissions (see below)

## Required IAM Permissions

Your AWS credentials need the following permissions:

```json
{
    "Version": "2012-10-17",
    "Statement": [
        {
            "Effect": "Allow",
            "Action": [
                "ce:GetCostAndUsage",
                "ce:GetReservationPurchaseRecommendation",
                "ce:GetRightsizingRecommendation",
                "ce:GetSavingsPlansUtilization",
                "ce:GetSavingsPlansUtilizationDetails",
                "ce:GetSavingsPlansPurchaseRecommendation",
                "ec2:DescribeInstances",
                "ec2:DescribeVolumes",
                "ec2:DescribeRegions",
                "rds:DescribeDBInstances",
                "rds:DescribeDBClusters",
                "eks:ListClusters",
                "eks:DescribeCluster",
                "eks:ListNodegroups",
                "eks:DescribeNodegroup",
                "ecs:ListClusters",
                "ecs:DescribeClusters",
                "ecs:ListServices",
                "ecs:DescribeServices",
                "ecs:ListContainerInstances",
                "ecs:DescribeTaskDefinition",
                "cloudwatch:GetMetricStatistics"
            ],
            "Resource": "*"
        }
    ]
}
```

## Project Structure

```
AWS-cost-audit/
├── main.py                    # Main application entry point
├── requirements.txt           # Python dependencies
├── .env.example              # Environment variables template
├── README.md                 # This file
├── src/
│   ├── aws_session.py        # AWS session management
│   ├── cost_analyzer.py      # Cost Explorer integration
│   ├── report_generator.py   # HTML/JSON report generation
│   ├── templates/
│   │   └── report_template.html  # HTML report template
│   └── analyzers/
│       ├── ec2_analyzer.py   # EC2 resource analysis
│       ├── rds_analyzer.py   # RDS resource analysis
│       ├── eks_analyzer.py   # EKS cluster analysis
│       └── ecs_analyzer.py   # ECS cluster analysis
└── reports/                  # Generated reports (created automatically)
```

## Troubleshooting

### Common Issues

1. **Authentication Errors**
   - Verify AWS credentials are correctly configured
   - Check IAM permissions
   - Ensure region is accessible

2. **Missing Dependencies**
   ```bash
   pip install --upgrade -r requirements.txt
   ```

3. **Region Access Issues**
   - Some regions may require explicit opt-in
   - Check AWS Service Health Dashboard

4. **CloudWatch Metrics Not Available**
   - Metrics may not be available for very new resources
   - Some services require detailed monitoring to be enabled

### Logging

The application creates a log file `aws_cost_optimizer.log` with detailed execution information. Use `--verbose` flag for more detailed console output.

## Contributing

1. Fork the repository
2. Create a feature branch
3. Make your changes
4. Add tests if applicable
5. Submit a pull request

## License

This project is licensed under the MIT License.

## Support

For issues and questions:
1. Check the troubleshooting section
2. Review the log files
3. Create an issue with detailed information about your environment and error messages

## Security

- Never commit AWS credentials to version control
- Use IAM roles when possible
- Follow the principle of least privilege for IAM permissions
- Regularly rotate access keys
