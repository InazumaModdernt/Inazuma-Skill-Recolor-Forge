import os

PROJECT_ROOT = os.path.dirname(os.path.abspath(__file__))

def get_path(*segments):
    return os.path.join(PROJECT_ROOT, "..", *segments)

def get_data_path(*segments):
    return os.path.join(PROJECT_ROOT, "..", "data", *segments)

def get_output_path(*segments):
    return os.path.join(PROJECT_ROOT, "..", "output", *segments)

def get_logs_path(*segments):
    return os.path.join(PROJECT_ROOT, "..", "logs", *segments)
