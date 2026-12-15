"""Finite Vite builds must retain every asset and all diagnostic bytes."""
import unittest

import vite_routes as route


class ViteRoutes(unittest.TestCase):
    def test_finite_local_build_commands(self):
        for args in [["vite", "build"], ["/project/node_modules/.bin/vite", "build", "web"],
                     ["vite", "build", "--mode", "staging", "--outDir=release"],
                     ["npx", "--no-install", "vite", "build", "--config", "vite.config.js"]]:
            self.assertTrue(route.eligible(args), args)

    def test_live_download_unknown_and_machine_modes_stay_native(self):
        for args in [[], ["vite"], ["vite", "dev"], ["vite", "preview"],
                     ["vite", "build", "--watch"], ["vite", "build", "-w"],
                     ["vite", "build", "--help"], ["vite", "--version"],
                     ["vite", "build", "--json"], ["vite", "build", "--manifest"],
                     ["npx", "vite", "build"], ["npx", "--yes", "vite", "build"],
                     ["npm", "run", "build"], ["vite", "build", "--unknown"],
                     ["vite", "build", "--mode"], ["vite", "build", "one", "two"]]:
            self.assertFalse(route.eligible(args), args)

    def test_asset_paths_sizes_order_and_unknown_output_roundtrip(self):
        raw = ("vite v8 building production...\ntransforming...\n" + "".join(
            f"dist/assets/deep_component_directory/shared_generated_chunk_outputs/chunk-{i}.js "
            f"{i}.20 kB │ gzip: {i}.10 kB\n" for i in range(50))
            + "WARNING preserve this custom plugin diagnostic\n✓ built in 1.20s\n").encode()
        compact = route.compact(raw)
        self.assertLess(len(compact), len(raw))
        self.assertEqual(route.expand(compact), raw)
        self.assertIn(b"WARNING preserve this custom plugin diagnostic", compact)
        self.assertIn(b"49.20 kB", compact)

    def test_unrecognized_and_unsafe_streams_remain_raw(self):
        for raw in [b"", b"one diagnostic\n", b"invalid\xff\n", b"\x1b[0m\n",
                    b"progress\r\n", b"binary\x00\n", b"no final newline"]:
            self.assertEqual(route.compact(raw), raw)
            self.assertEqual(route.expand(raw), raw)


if __name__ == "__main__":
    unittest.main()
