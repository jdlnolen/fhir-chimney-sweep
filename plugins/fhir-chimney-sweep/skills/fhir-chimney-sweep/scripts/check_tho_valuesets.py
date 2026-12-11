#!/usr/bin/env python3
"""Check StructureDefinition ValueSet bindings against a pinned THO package."""
import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path


THO_PACKAGES = {'hl7.terminology', 'hl7.terminology.r4', 'hl7.terminology.r5'}
ADDITIONAL_EXTENSIONS = {
    'http://hl7.org/fhir/tools/StructureDefinition/additional-binding',
    'http://hl7.org/fhir/5.0/StructureDefinition/extension-ElementDefinition.binding.additional',
}
LEGACY_EXTENSIONS = {
    'http://hl7.org/fhir/StructureDefinition/elementdefinition-minValueSet': 'minimum',
    'http://hl7.org/fhir/StructureDefinition/elementdefinition-maxValueSet': 'maximum',
}


def binding_references(binding):
    yield 'primary', binding.get('strength'), binding.get('valueSet')
    for additional in binding.get('additional', []):
        yield 'additional', additional.get('purpose'), additional.get('valueSet')
    for extension in binding.get('extension', []):
        url = extension['url']
        if url in LEGACY_EXTENSIONS:
            canonical = extension.get('valueCanonical') or extension.get('valueUri')
            yield 'additional', LEGACY_EXTENSIONS[url], canonical
        elif url in ADDITIONAL_EXTENSIONS:
            parts = {part['url']: part for part in extension.get('extension', [])}
            yield ('additional', parts.get('purpose', {}).get('valueCode'),
                   parts.get('valueSet', {}).get('valueCanonical'))


def audit(definition, package, index):
    if definition.get('resourceType') != 'StructureDefinition':
        raise ValueError('Expected a FHIR StructureDefinition JSON resource')
    snapshot = definition.get('snapshot', {}).get('element', [])
    elements = snapshot or definition.get('differential', {}).get('element', [])
    if not elements:
        raise ValueError('StructureDefinition has no snapshot or differential elements')
    if package.get('name') not in THO_PACKAGES or not package.get('version'):
        raise ValueError('Expected a versioned HL7 Terminology package')

    versions_by_url = defaultdict(set)
    for entry in index['files']:
        if entry['resourceType'] == 'ValueSet':
            versions_by_url[entry['url']].add(entry.get('version') or '')
    if not versions_by_url:
        raise ValueError('THO package index contains no ValueSets')

    results = []
    for element in elements:
        for kind, strength_or_purpose, canonical in binding_references(element.get('binding', {})):
            if not canonical:
                continue
            url, _, version = canonical.partition('|')
            versions = versions_by_url.get(url, set())
            if '#' in canonical:
                status = 'fragment-needs-resolution'
            elif not versions:
                status = 'not-in-tho'
            elif version and version not in versions:
                status = 'version-not-in-tho'
            else:
                status = 'in-tho'
            results.append({
                'element': element.get('id') or element['path'],
                'kind': kind,
                'strength_or_purpose': strength_or_purpose,
                'canonical': canonical,
                'status': status,
                'tho_versions': sorted(versions - {''}),
            })

    return {
        'structure_definition': definition.get('url'),
        'fhir_version': definition.get('fhirVersion'),
        'elements_from': 'snapshot' if snapshot else 'differential',
        'tho_package': f"{package['name']}#{package['version']}",
        'tho_package_url': package.get('url'),
        'summary': dict(Counter(row['status'] for row in results)),
        'bindings': results,
    }


def read_json(path):
    return json.loads(path.read_text(encoding='utf-8'))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('definition', type=Path, help='StructureDefinition JSON from the reviewed build')
    parser.add_argument('tho_package', type=Path, help='Extracted package directory containing package.json and .index.json')
    args = parser.parse_args()
    try:
        result = audit(read_json(args.definition),
                       read_json(args.tho_package / 'package.json'),
                       read_json(args.tho_package / '.index.json'))
    except (OSError, ValueError, TypeError, KeyError) as exc:
        parser.exit(2, f'THO lookup unavailable: {exc}\n')
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
