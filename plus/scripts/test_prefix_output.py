"""Literal dictionary lookalikes must survive compact/expand unchanged."""
import unittest

import prefix_output as codec


class PrefixOutput(unittest.TestCase):
    def test_literal_headers_and_plausible_payloads_roundtrip(self):
        header = codec.header("rust").encode()
        for tail in [b"literal unfiltered output\n", b"@0=\"native prefix\"\n@0:literal\n",
                     b"@raw: literal bytes follow\nraw\xff", b"@raw=not base64\n", b"@0=bad json\n@0:tail\n",
                     b"", b"\xff\x00\r\x1b\n", b"tail without newline"]:
            raw = header + tail
            packed = codec.compact(raw, "rust", r"(.+?:)(.*)")
            self.assertEqual(codec.expand(packed, "rust"), raw)
            self.assertTrue(packed.endswith(raw))  # Unknown content remains visible.

    def test_other_magic_and_binary_literals_are_protected(self):
        for raw in [codec.header("go").encode() + b"literal", b"RTK-CTEST-v1\nliteral\xff\x00"]:
            for kind in ["rust", "go", "packages"]:
                packed = codec.protect(raw, kind)
                self.assertNotEqual(packed, raw)
                self.assertTrue(packed.endswith(raw))
                self.assertEqual(codec.expand(packed, kind), raw)
        self.assertEqual(codec.protect(b"ordinary output\n", "go"), b"ordinary output\n")

    def test_nested_encoded_output_roundtrips_one_layer(self):
        raw = b"/long/repeated/project/source.rs:1:2: warning: example\n" * 40
        packed = codec.compact(raw, "rust", r"(.+?:)(.*)")
        self.assertNotEqual(packed, raw)
        self.assertEqual(codec.expand(packed, "rust"), raw)
        nested = codec.compact(packed, "rust", r"(.+?:)(.*)")
        self.assertEqual(codec.expand(nested, "rust"), packed)
        other = codec.compact(packed, "go", r"(.+?:)(.*)")
        self.assertEqual(codec.expand(other, "go"), packed)

    def test_existing_dictionary_bytes_remain_identical(self):
        prefix = "/long/repeated/project/source.rs:"
        raw = (prefix + "1:2: warning: example\n").encode() * 40
        expected = (codec.header("rust") + '@0="' + prefix + '"\n'
                    + "@0:1:2: warning: example\n" * 40).encode()
        self.assertEqual(codec.compact(raw, "rust", r"(.+?:)(.*)"), expected)

    def test_malformed_envelopes_are_raw_safe(self):
        header = codec.header("rust").encode()
        for tail in [b"", b"literal\n", b"@0=bad json\n@0:x\n", b"@0=[]\n@0:x\n",
                     b"@0=\"p\"\n@1:x\n", b"@0=\"p\"\n@0=\"q\"\n@0:x\n",
                     b"@1=\"p\"\n@1:x\n", b"@0=\"p\"\n@0:x", b"@0=\"p\"\n@0:x\n\xff\n",
                     b"@raw=not base64\n", b"@raw=aGVsbG8=\nextra\n", b"@raw=aGVsbG8=",
                     b"@0=\"p\"\n@raw=aGVsbG8=\n", codec.LITERAL, codec.LITERAL + b"ordinary bytes"]:
            raw = header + tail
            self.assertEqual(codec.expand(raw, "rust"), raw, tail)


if __name__ == "__main__":
    unittest.main()
