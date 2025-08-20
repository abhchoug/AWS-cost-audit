# AWS Region Configuration

## Overview
The AWS Cost Optimizer now supports specifying target regions to avoid credential scope issues, especially when working with AWS GovCloud or other isolated AWS partitions.

## Usage

### Default Region
By default, the analyzer uses `us-gov-east-1` to work with AWS GovCloud credentials:

```bash
python3 main.py
```

### Specify Custom Region
Use the `--region` parameter to analyze a specific region:

```bash
# Analyze US West 2 region
python3 main.py --region us-west-2

# Analyze EU West 1 region  
python3 main.py --region eu-west-1

# Analyze AWS GovCloud East region
python3 main.py --region us-gov-east-1
```

### Command Line Options
```bash
python3 main.py --help
```

Available options:
- `--region REGION`: AWS region to analyze (default: us-gov-east-1)
- `--days DAYS`: Number of days for analysis (default: 30)
- `--output-dir DIR`: Output directory for reports (default: reports)
- `--verbose, -v`: Enable verbose logging

## AWS GovCloud Support
The tool is optimized for AWS GovCloud environments:

- **Default region**: `us-gov-east-1`
- **Credential scope**: Automatically handles GovCloud credential restrictions
- **Region filtering**: Prevents attempts to access commercial regions with GovCloud credentials

## Examples

### Basic GovCloud Analysis
```bash
python3 main.py --verbose
```

### Custom Region with Extended Period
```bash
python3 main.py --region us-west-2 --days 60 --verbose
```

### Full Analysis with Custom Output Directory
```bash
python3 main.py --region us-gov-east-1 --days 90 --output-dir ./custom-reports --verbose
```

## Troubleshooting

### Credential Errors
If you see "Unable to locate credentials" errors:

1. Check your AWS credentials:
   ```bash
   aws sts get-caller-identity --region us-gov-east-1
   ```

2. Ensure your credentials match the target region:
   - GovCloud credentials: Use `--region us-gov-east-1` or `--region us-gov-west-1`
   - Commercial credentials: Use commercial regions like `--region us-east-1`

3. Verify your AWS profile is configured:
   ```bash
   aws configure list
   ```

### Region Access Issues
- GovCloud credentials cannot access commercial AWS regions
- Commercial credentials cannot access GovCloud regions
- Always specify the correct region for your credential type
