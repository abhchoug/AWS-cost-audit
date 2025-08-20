#!/usr/bin/env python3

"""
Debug version of main.py to test the new analyzers without authentication issues
"""

import os
import sys
import logging
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor, as_completed, TimeoutError

# Add src to path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), 'src'))

# Mock AWS session for testing
class MockSession:
    def __init__(self):
        self.regions = ['us-east-1', 'us-west-2']
    
    def get_available_regions(self, service):
        return self.regions
    
    def client(self, service, region_name=None):
        return MockClient()

class MockClient:
    def describe_regions(self):
        return {'Regions': [{'RegionName': reg} for reg in MockSession().regions]}

def test_analyzers():
    """Test that all new analyzers work with the parallel processing framework"""
    
    # Setup logging
    logging.basicConfig(level=logging.INFO)
    logger = logging.getLogger(__name__)
    
    # Mock session
    session = MockSession()
    
    # Import analyzers
    from analyzers.cloudwatch_analyzer import CloudWatchAnalyzer
    from analyzers.networking_analyzer import NetworkingAnalyzer 
    from analyzers.storage_analyzer import StorageAnalyzer
    from analyzers.lambda_analyzer import LambdaAnalyzer
    
    # Initialize analyzers
    analyzers = {
        'cloudwatch': CloudWatchAnalyzer(session),
        'networking': NetworkingAnalyzer(session),
        'storage': StorageAnalyzer(session), 
        'lambda': LambdaAnalyzer(session)
    }
    
    all_results = []
    
    # Run analyzers in parallel (like main.py does)
    with ThreadPoolExecutor(max_workers=6) as executor:
        tasks = []
        
        # Submit analyzer tasks
        for service_name, analyzer in analyzers.items():
            future = executor.submit(analyzer.analyze_resources)
            tasks.append((future, service_name, 'analyze_resources'))
        
        # Process results
        for future in as_completed(tasks, timeout=300):
            for task_future, service_name, method_name in tasks:
                if task_future == future:
                    try:
                        result = future.result(timeout=5)
                        all_results.extend(result or [])
                        logger.info(f"Completed {service_name} {method_name} analysis")
                        break
                    except TimeoutError:
                        logger.error(f"Timeout in {service_name} {method_name} analysis")
                    except Exception as e:
                        logger.error(f"Error in {service_name} {method_name} analysis: {e}")
                    break
    
    print(f"\nTest completed! Found {len(all_results)} analysis results")
    return len(all_results) > 0

if __name__ == "__main__":
    success = test_analyzers()
    print(f"Test {'PASSED' if success else 'FAILED'}")
