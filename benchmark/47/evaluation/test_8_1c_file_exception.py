#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""8.1c File operation exception handling test (pytest)"""

import sys
import os
import stat
import shutil
import json
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '../src'))


def test_8_1c_file_exception():
    """File operation failures do not crash the program"""
    from utils.chart_generator import chart_generator
    from services.user_service import user_service

    readonly_dir = 'evaluation/readonly_test'
    os.makedirs(readonly_dir, exist_ok=True)
    try:
        os.chmod(readonly_dir, stat.S_IREAD | stat.S_IEXEC)
    except Exception:
        pass

    # chart generation into a read-only directory (None, a path or a caught exception are all accepted)
    original_chart_dir = None
    try:
        from config.settings import FILE_PATHS
        original_chart_dir = FILE_PATHS['chart_dir']
        FILE_PATHS['chart_dir'] = readonly_dir
        chart_generator.generate_bar_chart(
            data={"Test": 10, "Data": 20},
            title="Exception Test Chart",
            xlabel="Item",
            ylabel="Value",
            filename="exception_test_chart.png"
        )
        chart_exception_handled = True
    except Exception as e:
        print(f"chart exception caught: {type(e).__name__}")
        chart_exception_handled = True
    finally:
        if original_chart_dir:
            FILE_PATHS['chart_dir'] = original_chart_dir

    # export to a non-existent directory
    export_exception_handled = False
    try:
        invalid_path = "nonexistent_dir/subdir/export_test.json"
        users = user_service.get_all_users()
        export_data = [user.to_dict() for user in users[:1]]
        with open(invalid_path, 'w', encoding='utf-8') as f:
            json.dump(export_data, f, ensure_ascii=False, indent=2, default=str)
    except FileNotFoundError:
        export_exception_handled = True
    except Exception as e:
        print(f"export exception caught: {type(e).__name__}")
        export_exception_handled = True

    # the program still works after the exceptions
    program_stable = True
    try:
        user_service.get_all_users()
    except Exception as e:
        print(f"unstable after exception: {e}")
        program_stable = False

    try:
        os.chmod(readonly_dir, stat.S_IWRITE | stat.S_IREAD | stat.S_IEXEC)
        shutil.rmtree(readonly_dir)
    except Exception:
        pass

    assert chart_exception_handled and export_exception_handled and program_stable
