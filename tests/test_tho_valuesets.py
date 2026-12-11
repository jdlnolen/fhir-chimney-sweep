import sys
from pathlib import Path
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] /
    'plugins/fhir-chimney-sweep/skills/fhir-chimney-sweep/scripts'))
from check_tho_valuesets import audit


class THOValueSetTests(unittest.TestCase):
    package = {'name': 'hl7.terminology', 'version': '7.5.0'}
    canonical = 'http://hl7.org/fhir/ValueSet/published-in-tho'
    index = {'files': [
        {'resourceType': 'ValueSet', 'url': canonical, 'version': '2.0'},
        {'resourceType': 'CodeSystem', 'url': 'http://terminology.hl7.org/CodeSystem/only-a-system'},
    ]}

    def test_exact_canonical_version_and_additional_bindings(self):
        definition = {
            'resourceType': 'StructureDefinition',
            'snapshot': {'element': [
                {'path': 'Example.code', 'binding': {
                    'strength': 'required', 'valueSet': self.canonical + '|2.0',
                    'additional': [{'purpose': 'starter', 'valueSet': self.canonical + '|1.0'}],
                }},
                {'id': 'Example.other:slice', 'path': 'Example.other', 'binding': {
                    'strength': 'preferred',
                    'valueSet': 'http://terminology.hl7.org/CodeSystem/only-a-system',
                }},
                {'path': 'Example.containedCode', 'binding': {'valueSet': '#local'}},
            ]},
            'differential': {'element': [{'path': 'Ignored'}]},
        }
        result = audit(definition, self.package, self.index)
        self.assertEqual(result['elements_from'], 'snapshot')
        rows = result['bindings']
        self.assertEqual([row['status'] for row in rows], [
            'in-tho', 'version-not-in-tho', 'not-in-tho', 'fragment-needs-resolution',
        ])
        self.assertEqual(rows[1]['strength_or_purpose'], 'starter')
        self.assertEqual(rows[1]['tho_versions'], ['2.0'])
        self.assertEqual(rows[2]['element'], 'Example.other:slice')

    def test_legacy_extensions_in_differential(self):
        definition = {
            'resourceType': 'StructureDefinition',
            'differential': {'element': [
                {'path': 'Example.code', 'binding': {'extension': [
                    {'url': 'http://hl7.org/fhir/StructureDefinition/elementdefinition-maxValueSet',
                     'valueCanonical': self.canonical},
                    {'url': 'http://hl7.org/fhir/tools/StructureDefinition/additional-binding',
                     'extension': [{'url': 'valueSet', 'valueCanonical': self.canonical},
                                   {'url': 'purpose', 'valueCode': 'candidate'}]},
                    {'url': 'http://hl7.org/fhir/5.0/StructureDefinition/extension-ElementDefinition.binding.additional',
                     'extension': [{'url': 'valueSet', 'valueCanonical': self.canonical},
                                   {'url': 'purpose', 'valueCode': 'required'}]},
                ]}},
            ]},
        }
        result = audit(definition, self.package, self.index)
        self.assertEqual(result['elements_from'], 'differential')
        self.assertEqual(result['summary'], {'in-tho': 3})
        self.assertEqual([row['strength_or_purpose'] for row in result['bindings']],
                         ['maximum', 'candidate', 'required'])
        with self.assertRaisesRegex(ValueError, 'contains no ValueSets'):
            audit(definition, self.package, {'files': []})
