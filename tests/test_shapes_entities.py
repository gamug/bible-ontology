"""TASK-033: ontology/shapes/entities.ttl constrains named entities, name forms, locations and AI descriptions."""

import unittest

from shacl_helper import findings

VIOLATION = "Violation"
WARNING = "Warning"

# Each fixture breaks one rule; the value is exactly what must be reported.
CASES = {
    "conforming": set(),
    "missing-sourceTag": {("sourceTag", VIOLATION)},
    "blank-sourceTag": {("sourceTag", VIOLATION)},
    "two-sourceTag": {("sourceTag", VIOLATION)},
    "number-sourceTag": {("sourceTag", VIOLATION)},
    "missing-labelEn": {("labelEn", VIOLATION)},
    "blank-labelEn": {("labelEn", VIOLATION)},
    "two-labelEn": {("labelEn", VIOLATION)},
    "number-labelEn": {("labelEn", VIOLATION)},
    "form-not-a-form": {("hasForm", VIOLATION)},
    "two-excluded": {("excluded", VIOLATION)},
    "text-excluded": {("excluded", VIOLATION)},
    "excluded-person": {("excludedDomain", VIOLATION)},
    "number-wikidata": {("wikidataId", VIOLATION)},
    "wikidata-on-person": {("wikidataDomain", VIOLATION)},
    "undeclared-entity": {("Entity", VIOLATION)},
    "missing-originalText": {("originalText", VIOLATION)},
    "blank-originalText": {("originalText", VIOLATION)},
    "two-originalText": {("originalText", VIOLATION)},
    "number-originalText": {("originalText", VIOLATION)},
    "two-translatedName": {("translatedName", VIOLATION)},
    "number-translatedName": {("translatedName", VIOLATION)},
    "two-dStrong": {("dStrong", VIOLATION)},
    "number-dStrong": {("dStrong", VIOLATION)},
    "missing-occursIn": {("occursIn", VIOLATION)},
    "occursIn-not-passage": {("occursIn", VIOLATION)},
    "formOf-not-entity": {("formOf", VIOLATION)},
    "undeclared-form": {("NameForm", VIOLATION)},
    "missing-latitude": {("latitude", VIOLATION)},
    "low-latitude": {("latitude", VIOLATION)},
    "high-latitude": {("latitude", VIOLATION)},
    "two-latitude": {("latitude", VIOLATION)},
    "integer-latitude": {("latitude", VIOLATION)},
    "missing-longitude": {("longitude", VIOLATION)},
    "low-longitude": {("longitude", VIOLATION)},
    "high-longitude": {("longitude", VIOLATION)},
    "two-longitude": {("longitude", VIOLATION)},
    "integer-longitude": {("longitude", VIOLATION)},
    "negative-confidence": {("confidence", VIOLATION)},
    "two-confidence": {("confidence", VIOLATION)},
    "integer-confidence": {("confidence", VIOLATION)},
    "missing-confidence": {("confidenceGiven", WARNING)},
    "missing-wikidata": {("wikidataGiven", WARNING)},
    "number-tipnrTag": {("tipnrTag", VIOLATION)},
    "missing-source": {("locationSource", VIOLATION)},
    "source-not-a-source": {("locationSource", VIOLATION)},
    "two-source": {("locationSource", VIOLATION)},
    "undeclared-location": {("Location", VIOLATION)},
    "osm-licence": {("LocationNotOsm", VIOLATION)},
    "osm-name": {("LocationNotOsm", VIOLATION)},
    "missing-aiGenerated": {("aiGenerated", VIOLATION)},
    "missing-aiField": {("aiField", VIOLATION)},
    "missing-aiModel": {("aiModel", VIOLATION)},
    "missing-generatedOn": {("generatedOn", VIOLATION)},
    "missing-describes": {("describes", VIOLATION)},
    "aiGenerated-false": {("aiGenerated", VIOLATION)},
    "aiGenerated-text": {("aiGenerated", VIOLATION)},
    "aiGenerated-two": {("aiGenerated", VIOLATION)},
    "aiField-unknown": {("aiField", VIOLATION)},
    "aiField-two": {("aiField", VIOLATION)},
    "two-aiModel": {("aiModel", VIOLATION)},
    "number-aiModel": {("aiModel", VIOLATION)},
    "blank-aiModel": {("aiModel", VIOLATION)},
    "two-generatedOn": {("generatedOn", VIOLATION)},
    "number-generatedOn": {("generatedOn", VIOLATION)},
    "blank-generatedOn": {("generatedOn", VIOLATION)},
    "two-descriptionText": {("descriptionText", VIOLATION)},
    "number-descriptionText": {("descriptionText", VIOLATION)},
    "blank-descriptionText": {("descriptionText", VIOLATION)},
    "describes-two": {("describes", VIOLATION)},
    "describes-passage": {("describes", VIOLATION)},
    "ai-source-not-a-source": {("aiSource", VIOLATION)},
    "ai-two-sources": {("aiSource", VIOLATION)},
    "undeclared-ai": {("AiDescription", VIOLATION)},
    "untyped-originalText": {("NameFormTyped", VIOLATION)},
    "untyped-translatedName": {("NameFormTyped", VIOLATION)},
    "untyped-dStrong": {("NameFormTyped", VIOLATION)},
    "untyped-occursIn": {("NameFormTyped", VIOLATION)},
    "untyped-formOf": {("NameFormTyped", VIOLATION)},
    "untyped-latitude": {("LocationTyped", VIOLATION)},
    "untyped-longitude": {("LocationTyped", VIOLATION)},
    "untyped-confidence": {("LocationTyped", VIOLATION)},
    "untyped-tipnrTag": {("LocationTyped", VIOLATION)},
    "untyped-aiGenerated": {("AiDescriptionTyped", VIOLATION)},
    "untyped-aiField": {("AiDescriptionTyped", VIOLATION)},
    "untyped-aiModel": {("AiDescriptionTyped", VIOLATION)},
    "untyped-generatedOn": {("AiDescriptionTyped", VIOLATION)},
    "untyped-descriptionText": {("AiDescriptionTyped", VIOLATION)},
    "untyped-describes": {("AiDescriptionTyped", VIOLATION)},
    "untyped-sourceTag": {("sourceTagDomain", VIOLATION)},
    "untyped-labelEn": {("labelDomain", VIOLATION)},
    "untyped-hasForm": {("hasFormDomain", VIOLATION)},
    "untyped-excluded": {("excludedDomain", VIOLATION)},
    "untyped-wikidataId": {("wikidataDomain", VIOLATION)},
}


class EntityShapesTest(unittest.TestCase):
    def test_each_fixture_reports_exactly_its_rule(self):
        for case, expected in CASES.items():
            with self.subTest(case=case):
                self.assertEqual(findings("entities", case), expected)


if __name__ == "__main__":
    unittest.main()
