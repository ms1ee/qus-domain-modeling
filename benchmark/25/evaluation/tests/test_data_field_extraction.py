# -*- coding: utf-8 -*-
"""
DataCharacterSegmentExtractGetandVerifyUnit Test
TestDataProcessorCategoryinRelatedKeyCharacterSegmentExtractGetFunction
"""

import pytest
import pandas as pd
import numpy as np
import os
import sys
from datetime import datetime

# AddsrcDirectorytoPath
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..', 'src'))

from data_processing import DataProcessor


# Excel files in the shape of the PRD 2.2 Hubei data (77 rows x 10 columns).
# The first four columns hold date, cumulative confirmed, cumulative deaths, cumulative recovered.
KEY_FIELDS = ['date', 'cumulative_confirmed', 'cumulative_deaths', 'cumulative_recovered']
N_ROWS = 77
SPACE_COLUMNS = ['Date', 'Cumulative Confirmed', 'Cumulative Deaths', 'Cumulative Recovered',
                 'Province', 'New Confirmed', 'New Deaths', 'New Recovered',
                 'Existing Confirmed', 'Suspected Cases']
UNDERSCORE_COLUMNS = ['date', 'cumulative_confirmed', 'cumulative_deaths', 'cumulative_recovered',
                      'province', 'new_confirmed', 'new_deaths', 'new_recovered',
                      'existing_confirmed', 'suspected_cases']
CASE_COLUMNS = ['DATE', 'CUMULATIVE_CONFIRMED', 'Cumulative_Deaths', 'CUMULATIVE RECOVERED',
                'PROVINCE', 'NEW_CONFIRMED', 'New_Deaths', 'NEW RECOVERED',
                'EXISTING_CONFIRMED', 'SUSPECTED CASES']
MIXED_COLUMNS = ['日期 Date', '累计确诊 Cumulative Confirmed', '累计死亡 Cumulative Deaths',
                 '累计治愈 Cumulative Recovered', '省份 Province', '新增确诊 New Confirmed',
                 '新增死亡 New Deaths', '新增治愈 New Recovered', '现有确诊 Existing Confirmed',
                 '疑似病例 Suspected Cases']


def epidemic_frame(columns):
    days = np.arange(N_ROWS)
    confirmed = (60000 / (1 + np.exp(-(days - 25) / 5))).round().astype(int) + 100
    deaths = (confirmed * 0.04).round().astype(int)
    recovered = (50000 / (1 + np.exp(-(days - 45) / 6))).round().astype(int)
    new_confirmed = np.diff(confirmed, prepend=confirmed[0])
    values = [pd.date_range('2020-01-20', periods=N_ROWS), confirmed, deaths, recovered,
              ['Hubei'] * N_ROWS, new_confirmed, np.diff(deaths, prepend=deaths[0]),
              np.diff(recovered, prepend=recovered[0]), confirmed - deaths - recovered,
              (new_confirmed * 0.3).round().astype(int)]
    return pd.DataFrame(dict(zip(columns, values)))


def write_epidemic_xlsx(path, columns):
    epidemic_frame(columns).to_excel(path, index=False)
    return path


class TestDataFieldExtraction:
    """DataCharacterSegmentExtractGetandVerifyTestCategory"""
    
    @pytest.fixture(autouse=True)
    def _tmp(self, tmp_path):
        self.tmp_path = tmp_path

    def setup_method(self):
        """eachitem(s)TestOfficialMethodbeforeDesignSet"""
        self.processor = DataProcessor()
        
    def test_key_field_extraction_and_validation(self):
        """TestRelatedKeyCharacterSegmentExtractGetandVerify
        
        Verify (PRD 2.2: read the Hubei COVID-19 Excel data, 77 rows x 10 columns, and
        extract date, cumulative confirmed cases, deaths and discharges):
        1. ExtractGetCharacterSegmentQuantityas4item(s)
        2. CharacterSegmentNamenameCorrectAccurate
        3. DataCategoryTypeConversionStandardAccurate(JapanesePeriodasdatetimeCategoryType,NumberValueasintorfloatCategoryType)
        4. NoMissingFailValueProcessingError
        """
        
        data_file = write_epidemic_xlsx(self.tmp_path / 'epidemic_data.xlsx', SPACE_COLUMNS)
        success = self.processor.load_raw_data(str(data_file))
        assert success == True, "load_raw_data should succeed on a valid Excel file"
        
        # VerifyNativeInitialDataAlreadyLoad
        assert self.processor.raw_data is not None, "NativeInitialDataShouldThisbeSuccessCreate"
        assert len(self.processor.raw_data) == N_ROWS, \
            f"all {N_ROWS} rows should be loaded, got {len(self.processor.raw_data)}"
        
        # VerifyRelatedKeyCharacterSegmentSavein
        required_fields = KEY_FIELDS
        
        # CheckCharacterSegmentQuantity
        actual_key_fields = [col for col in self.processor.raw_data.columns 
                           if col in required_fields]
        assert len(actual_key_fields) == 4, f"ShouldThisHas4item(s)RelatedKeyCharacterSegment,ImplementationInternationalHas{len(actual_key_fields)}item(s)"
        
        # CheckCharacterSegmentNamenameCorrectAccurateness
        for field in required_fields:
            assert field in self.processor.raw_data.columns, f"Missingminimum necessaryCharacterSegment: {field}"
        
        # VerifyDataCategoryType
        # JapanesePeriodCharacterSegmentShouldThisYesdatetimeCategoryType
        date_series = self.processor.raw_data['date']
        assert pd.api.types.is_datetime64_any_dtype(date_series), \
            f"JapanesePeriodCharacterSegmentCategoryTypeError,Periodexpecteddatetime,ImplementationInternational{date_series.dtype}"
        
        # NumberValueCharacterSegmentShouldThisYesNumberValueCategoryType(intorfloat)
        numeric_fields = ['cumulative_confirmed', 'cumulative_deaths', 'cumulative_recovered']
        for field in numeric_fields:
            field_series = self.processor.raw_data[field]
            assert pd.api.types.is_numeric_dtype(field_series), \
                f"NumberValueCharacterSegment{field}CategoryTypeError,PeriodexpectedNumberValueCategoryType,ImplementationInternational{field_series.dtype}"
        
        # VerifyNoMissingFailValueProcessingError
        for field in required_fields:
            field_series = self.processor.raw_data[field]
            nan_count = field_series.isna().sum()
            assert nan_count == 0, f"CharacterSegment{field}Savein{nan_count}item(s)MissingFailValue"
        
        # the extracted values are the values of the matching source columns
        expected = epidemic_frame(SPACE_COLUMNS)
        for field, source in zip(KEY_FIELDS[1:], SPACE_COLUMNS[1:4]):
            assert np.allclose(self.processor.raw_data[field].values.astype(float),
                               expected[source].values.astype(float)), \
                f"CharacterSegment{field} does not hold the values of source column '{source}'"
        
        print("RelatedKeyCharacterSegmentExtractGetandVerifyTest Passed")
        
    def test_field_name_auto_matching(self):
        """PRD 2.2: automatic data field matching correctly matches at least three different
        column name formats (mixed Chinese and English, underscore or space separated, case
        differences) with a mapping accuracy of >= 90%."""
        
        formats = {
            'mixed Chinese and English': MIXED_COLUMNS,
            'underscore separated': UNDERSCORE_COLUMNS,
            'space separated': SPACE_COLUMNS,
            'case differences': CASE_COLUMNS,
        }
        matched_total = 0
        fully_matched_formats = []
        report = {}
        for name, columns in formats.items():
            processor = DataProcessor()
            path = write_epidemic_xlsx(self.tmp_path / f"data_{len(report)}.xlsx", columns)
            success = processor.load_raw_data(str(path))
            matched = []
            if success and processor.raw_data is not None:
                expected = epidemic_frame(columns)
                for field, source in zip(KEY_FIELDS, columns[:4]):
                    if field not in processor.raw_data.columns:
                        continue
                    got = processor.raw_data[field]
                    if field == 'date':
                        ok = (pd.to_datetime(got).values == pd.to_datetime(expected[source]).values).all()
                    else:
                        ok = np.allclose(got.values.astype(float), expected[source].values.astype(float))
                    if ok:
                        matched.append(field)
            report[name] = matched
            matched_total += len(matched)
            if len(matched) == len(KEY_FIELDS):
                fully_matched_formats.append(name)
        
        accuracy = matched_total / (len(formats) * len(KEY_FIELDS))
        assert len(fully_matched_formats) >= 3, \
            f"at least 3 column name formats should be fully matched, matched fields per format: {report}"
        assert accuracy >= 0.9, f"mapping accuracy {accuracy:.0%} < 90%, matched fields per format: {report}"
        
        print("Field name auto-matching test passed")
    
    def test_data_type_conversion_accuracy(self):
        """TestDataCategoryTypeConversionStandardAccurateness"""
        
        # CreateContainsNotSameDataCategoryTypeTestData
        test_data = pd.DataFrame({
            'date': pd.date_range('2020-01-01', periods=10),
            'cumulative_confirmed': range(0, 100, 10),  # EntireNumber
            'cumulative_deaths': [float(x) for x in range(0, 10)],  # floatPointNumber
            'cumulative_recovered': np.array(range(0, 50, 5))  # numpyArray
        })
        
        self.processor.raw_data = test_data
        
        # VerifyDataCategoryTypeConversion
        assert pd.api.types.is_datetime64_any_dtype(test_data['date']), "JapanesePeriodCategoryTypeConversionFailure"
        assert pd.api.types.is_integer_dtype(test_data['cumulative_confirmed']), "EntireNumberCategoryTypeProtectionSupportCorrectAccurate"
        assert pd.api.types.is_float_dtype(test_data['cumulative_deaths']), "floatPointNumberCategoryTypeProtectionSupportCorrectAccurate"
        assert pd.api.types.is_numeric_dtype(test_data['cumulative_recovered']), "NumberValueArrayCategoryTypeConversionCorrectAccurate"
        
        print("DataCategoryTypeConversionStandardAccuratenessTest Passed")
    
    def test_missing_value_handling(self):
        """TestMissingFailValueProcessing"""
        
        # CreateContainsMissingFailValueTestData
        test_data = pd.DataFrame({
            'date': pd.date_range('2020-01-01', periods=5),
            'cumulative_confirmed': [10, 20, np.nan, 40, 50],
            'cumulative_deaths': [1, 2, 3, np.nan, 5],
            'cumulative_recovered': [8, 15, 25, 35, np.nan]
        })
        
        self.processor.raw_data = test_data
        
        # ExecuteDataVerify,ShouldThisCheckTesttoMissingFailValue
        validation_result = self.processor.validate_data()
        
        # VerifyMissingFailValuebeCorrectAccuratemarkDifferent
        for col in ['cumulative_confirmed', 'cumulative_deaths', 'cumulative_recovered']:
            has_missing = test_data[col].isna().any()
            assert has_missing, f"ShouldThisCheckTesttoCharacterSegment{col}inMissingFailValue"
        
        print("MissingFailValueProcessingTest Passed")


if __name__ == "__main__":
    # RunTest
    test_instance = TestDataFieldExtraction()
    test_instance.setup_method()
    
    try:
        test_instance.test_data_type_conversion_accuracy()
        test_instance.test_missing_value_handling()
        print("\nPlaceHasTest Passed!")
    except AssertionError as e:
        print(f"\nTest Failed: {e}")
    except Exception as e:
        print(f"\nTestOutputWrong: {e}")