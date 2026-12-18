"""Data management: default data path and loading matrices from files."""

import os

from utils.matrixFromFile import load_array

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_DATA_PATH = os.path.join(PROJECT_ROOT, "data", "matrix.txt")


class DataManager:
    def __init__(self, defaultDataPath=DEFAULT_DATA_PATH):
        self.defaultDataPath = defaultDataPath

    def resolve_path(self, input_path=None):
        if input_path is None or str(input_path).strip() == "":
            return self.defaultDataPath
        return input_path

    def load(self, path, model):
        return load_array(path, model)
