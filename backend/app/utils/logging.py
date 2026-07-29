# Helper function to find the next log filename
import os
import re


def get_next_log_filename():
    files = [f for f in os.listdir('..') if re.match(r'log_\d+\.xlsx$', f)]
    if not files:
        return "log_1.xlsx"
    numbers = [int(re.search(r'log_(\d+)\.xlsx', f).group(1)) for f in files]
    return f"log_{max(numbers) + 1}.xlsx"
