"""Finite Java build routes must preserve all diagnostics and unknown records."""
import unittest

import java_routes as route


class JavaRoutes(unittest.TestCase):
    def test_finite_builds_and_wrappers(self):
        for args in [["mvn", "-B", "-ntp", "test"], ["./mvnw", "-f", "space dir/pom.xml", "package"],
                     ["/usr/local/bin/mvn", "-DskipTests", "clean", "verify"],
                     ["gradle", "--no-daemon", "--console=plain", "build"],
                     ["./gradlew", "-p", "space dir", ":subproject:test", "--tests", "FixtureTest"],
                     ["/project/gradlew", "-Pfail=true", "test", "--stacktrace"]]:
            self.assertTrue(route.eligible(args), args)
        self.assertEqual(route.kind(["./mvnw", "test"]), "maven")
        self.assertEqual(route.kind(["gradlew", "build"]), "gradle")

    def test_publish_watch_machine_and_listing_are_native(self):
        for args in [["mvn", "deploy"], ["mvn", "help:evaluate"], ["mvn", "--version"],
                     ["mvn", "-DoutputType=json", "test"], ["mvn", "-l", "build.log", "test"],
                     ["mvn", "@arguments"], ["gradle", "--continuous", "test"],
                     ["gradle", "-t", "build"], ["gradle", "publish"], ["gradle", "tasks"],
                     ["gradle", "--console=rich", "test"], ["gradle", "-Pformat=json", "test"],
                     ["gradle", "--init-script", "extra.gradle", "test"], ["gradle", "bootRun"],
                     ["gradle", "--project-dir"], ["mvn", "-f"]]:
            self.assertFalse(route.eligible(args), args)

    def test_all_maven_compile_diagnostics_roundtrip(self):
        raw = ("[INFO] Build heading\n" + "".join(
            f"[ERROR] /project with spaces/very_long_source_directory/src/main/java/Fixture.java:[{i},20] "
            "cannot find symbol\n[ERROR]   symbol: method MISSING()\n"
            for i in range(1, 61)) + "[ERROR] BUILD FAILURE\nCUSTOM_UNKNOWN_MARKER\n").encode()
        packed = route.compact(raw, "maven")
        self.assertLess(len(packed), len(raw))
        self.assertEqual(route.expand(packed, "maven"), raw)
        self.assertIn(b"[60,20]", packed)
        self.assertIn(b"CUSTOM_UNKNOWN_MARKER", packed)

    def test_gradle_results_and_assertions_roundtrip(self):
        raw = ("".join(f"fixture.ImportantRegressionTest > identity_{i} {outcome}\n"
                       for i, outcome in enumerate(["PASSED", "SKIPPED", "FAILED"] * 30))
               + "AssertionError: FAILURE_MARKER\n at fixture.Test.java:20\n"
               "90 tests completed, 30 failed, 30 skipped\nBUILD FAILED in 1s\n").encode()
        packed = route.compact(raw, "gradle")
        self.assertLess(len(packed), len(raw))
        self.assertEqual(route.expand(packed, "gradle"), raw)
        for marker in [b"FAILURE_MARKER", b"identity_89", b"90 tests completed", b"30 skipped"]:
            self.assertIn(marker, packed)

    def test_unknown_colored_binary_and_incomplete_are_raw(self):
        for name in ["maven", "gradle"]:
            for raw in [b"unknown output\n", b"\xff\n", b"\x1b[0m\n", b"tail", b"a\x00\n"]:
                self.assertEqual(route.compact(raw, name), raw)
                self.assertEqual(route.expand(raw, name), raw)


if __name__ == "__main__":
    unittest.main()
