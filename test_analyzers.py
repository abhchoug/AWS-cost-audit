#!/usr/bin/env python3

"""
Test script to verify new analyzers have the correct method interface
"""

import sys
import os

# Add the src directory to the path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), 'src'))

from analyzers.cloudwatch_analyzer import CloudWatchAnalyzer
from analyzers.networking_analyzer import NetworkingAnalyzer
from analyzers.storage_analyzer import StorageAnalyzer
from analyzers.lambda_analyzer import LambdaAnalyzer

def test_analyzer_interface():
    """Test that all analyzers have the correct method interface"""
    
    # Mock session object
    class MockSession:
        def client(self, service, region_name=None):
            return MockClient()
    
    class MockClient:
        def describe_regions(self):
            return {'Regions': [{'RegionName': 'us-east-1'}, {'RegionName': 'us-west-2'}]}
    
    session = MockSession()
    
    print("Testing analyzer interfaces...")
    
    # Test CloudWatch analyzer
    try:
        cloudwatch_analyzer = CloudWatchAnalyzer(session)
        if hasattr(cloudwatch_analyzer, 'analyze_resources'):
            print("✓ CloudWatch analyzer has analyze_resources method")
        else:
            print("✗ CloudWatch analyzer missing analyze_resources method")
    except Exception as e:
        print(f"✗ CloudWatch analyzer error: {e}")
    
    # Test Networking analyzer
    try:
        networking_analyzer = NetworkingAnalyzer(session)
        if hasattr(networking_analyzer, 'analyze_resources'):
            print("✓ Networking analyzer has analyze_resources method")
        else:
            print("✗ Networking analyzer missing analyze_resources method")
    except Exception as e:
        print(f"✗ Networking analyzer error: {e}")
    
    # Test Storage analyzer
    try:
        storage_analyzer = StorageAnalyzer(session)
        if hasattr(storage_analyzer, 'analyze_resources'):
            print("✓ Storage analyzer has analyze_resources method")
        else:
            print("✗ Storage analyzer missing analyze_resources method")
    except Exception as e:
        print(f"✗ Storage analyzer error: {e}")
    
    # Test Lambda analyzer
    try:
        lambda_analyzer = LambdaAnalyzer(session)
        if hasattr(lambda_analyzer, 'analyze_resources'):
            print("✓ Lambda analyzer has analyze_resources method")
        else:
            print("✗ Lambda analyzer missing analyze_resources method")
    except Exception as e:
        print(f"✗ Lambda analyzer error: {e}")
    
    print("\nInterface test completed!")

if __name__ == "__main__":
    test_analyzer_interface()
