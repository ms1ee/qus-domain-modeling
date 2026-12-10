# -*- coding: utf-8 -*-
"""
Fairness Report Tests
"""

import re
import sys
import os
import pytest
import numpy as np
from io import StringIO
from contextlib import redirect_stdout

# Add src directory to Python path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '../../src'))

from modules.result_display import ResultDisplay
from modules.lottery_engine import LotteryEngine


def norm(s):
    # whitespace and hyphens removed, case ignored ("Z test" = "Z-test", "chi square" = "Chi-square")
    return re.sub(r"[\s\-]+", "", s).lower()


RANDOM_MARK = norm("Statistically consistent with randomness")  # PRD 2.4


def has_random_mark(text):
    # marker occurrences, ignoring negated ones ("not statistically consistent with randomness")
    t = norm(text)
    return any(not t[:m.start()].endswith("not") for m in re.finditer(re.escape(RANDOM_MARK), t))

class TestFairnessReport:
    """Fairness Report Test Class"""

    def setup_method(self):
        """Setup before tests"""
        self.display = ResultDisplay()
        self.engine = LotteryEngine()

    def test_statistical_tests(self):
        """Test Z-test and Chi-square test implementation"""
        # Prepare multi-department employee data
        employees = [
            {'name': 'Dept01 Employee1', 'employee_id': '0101001', 'score': 85, 'tenure': 24},
            {'name': 'Dept01 Employee2', 'employee_id': '0101002', 'score': 92, 'tenure': 18},
            {'name': 'Dept01 Employee3', 'employee_id': '0101003', 'score': 88, 'tenure': 30},
            {'name': 'Dept02 Employee1', 'employee_id': '0201001', 'score': 78, 'tenure': 36},
            {'name': 'Dept02 Employee2', 'employee_id': '0201002', 'score': 90, 'tenure': 12},
            {'name': 'Dept03 Employee1', 'employee_id': '0301001', 'score': 95, 'tenure': 48}
        ]

        # Simulate lottery results
        mock_results = {
            'Test Prize': [
                {'name': 'Dept01 Employee1', 'employee_id': '0101001', 'score': 85, 'tenure': 24},
                {'name': 'Dept02 Employee1', 'employee_id': '0201001', 'score': 78, 'tenure': 36}
            ]
        }

        self.display.set_results(mock_results)

        # Capture output
        output = StringIO()
        with redirect_stdout(output):
            self.display.display_fairness_report(employees)

        output_text = output.getvalue()

        # Verify Z-test related output
        text = norm(output_text)
        assert norm("Z-Test") in text, "Missing Z-test title"
        assert re.search(r"(overall|population|score)(mean|average)", text), "Missing overall score mean"
        assert norm("p-value") in text, "Missing p-value"

        # Verify Chi-square test related output
        assert norm("Chi-Square") in text, "Missing chi-square test title"

        print("Z-test and Chi-square test implementation test passed")

    def test_randomness_marking(self):
        """Test automatic randomness marking function (PRD 2.4: marked when p > 0.05)"""
        # 20 employees: department 01 scores 82..100, department 02 scores 102..120 (overall mean 101)
        employees = [
            {'name': f'Employee{i}', 'employee_id': f'{"01" if i <= 10 else "02"}01{i:03d}',
             'score': 80 + i*2, 'tenure': 24}
            for i in range(1, 21)
        ]
        by_name = {e['name']: e for e in employees}

        # (a) winners match the population: mean score 101, 2 per department -> Z and chi-square p = 1
        self.display.set_results({'Random Prize': [dict(by_name[f'Employee{i}']) for i in (9, 10, 11, 12)]})
        report_content = self.display.generate_report_content(employees)
        assert has_random_mark(report_content), "p-values > 0.05 but missing randomness marker"

        # (b) winners are the 6 highest scores, all in department 02 -> Z and chi-square p < 0.05
        self.display.set_results({'Random Prize': [dict(by_name[f'Employee{i}']) for i in range(15, 21)]})
        report_content = self.display.generate_report_content(employees)
        assert not has_random_mark(report_content), "p-values <= 0.05 but marked as consistent with randomness"

        print("Automatic randomness marking function test passed")

    def test_report_content_completeness(self):
        """Test report content completeness"""
        employees = [
            {'name': 'Zhang San', 'employee_id': '0101001', 'score': 85, 'tenure': 24},
            {'name': 'Li Si', 'employee_id': '0201002', 'score': 92, 'tenure': 18}
        ]

        mock_results = {
            'First Prize': [{'name': 'Zhang San', 'employee_id': '0101001', 'score': 85, 'tenure': 24}],
            'Second Prize': [{'name': 'Li Si', 'employee_id': '0201002', 'score': 92, 'tenure': 18}]
        }

        self.display.set_results(mock_results)

        # Generate complete report
        report_content = self.display.generate_report_content(employees)

        # Verify report structure completeness
        required_sections = [
            "Lottery System - Lottery Results Report" or "Lottery Results Report",
            "Generation Time:" or "Generated:",
            "Lottery Results" or "Results",
            "First Prize",
            "Second Prize",
            "Fairness Statistical Report" or "Fairness Report",
            "Report End" or "End of Report"
        ]

        # At least check for key sections
        assert "First Prize" in report_content, f"Report missing required part: First Prize"
        assert "Second Prize" in report_content, f"Report missing required part: Second Prize"

        print("Report content completeness test passed")
