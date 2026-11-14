import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import unittest
import time
from tests.test_api_endpoints import TestAPIEndpoints

suite = unittest.TestLoader().loadTestsFromTestCase(TestAPIEndpoints)
runner = unittest.TextTestRunner(verbosity=2)

print("Starting individual test method runs...")
for test in suite:
    test_name = test._testMethodName
    print(f"\n--- RUNNING {test_name} ---")
    t0 = time.time()
    res = unittest.TestResult()
    test.run(res)
    duration = time.time() - t0
    if res.wasSuccessful():
        print(f"PASSED {test_name} in {duration:.3f}s")
    else:
        print(f"FAILED/ERROR {test_name} in {duration:.3f}s:")
        for failure in res.failures:
            print("FAILURE:", failure[1])
        for error in res.errors:
            print("ERROR:", error[1])
