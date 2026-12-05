"""Bitcoin mining layer (every reported site) and color-coded map types."""
import unittest

from energymap import (CATEGORY_FILTERS, MARKER_COLORS, MINING_LARGE_MW, US_COUNTRY,
                       _validate_mining_sites, build_catalogs, load_data, load_eia_catalog,
                       load_mining_sites, load_project_localities, load_world_catalog,
                       location_label, marker_class)


class MiningSiteTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sites = load_mining_sites()
        rankings, curated = load_data()
        cls.catalogs = build_catalogs(rankings, curated, load_eia_catalog(),
                                      load_project_localities(), load_world_catalog(), cls.sites)

    def test_every_site_is_sourced(self):
        self.assertEqual(len(self.sites), 90)
        self.assertEqual(len({r["id"] for r in self.sites}), 90)
        self.assertIn("Bitcoin mining", CATEGORY_FILTERS)
        for row in self.sites:
            self.assertTrue(row["article"].startswith("https://bitcoinversus.tech/"))
            self.assertEqual(row["recordType"], "Bitcoin mining")
            if row["country"] == US_COUNTRY:
                self.assertTrue(row["state"])
            if row["lat"] is None:
                self.assertIn("not plotted", row["locationPrecision"])
        self.assertEqual(sum(r["lat"] is None for r in self.sites), 32)
        self.assertEqual(self.sites[0]["name"], "MARA Matagorda County campus")
        self.assertIsNone(self.sites[-1]["capacityMW"])

    def test_mining_view_is_global_only(self):
        c = self.catalogs
        self.assertEqual(len(c["Bitcoin mining ≥100 MW"]), 24)
        self.assertTrue(all(r["capacityMW"] >= MINING_LARGE_MW for r in c["Bitcoin mining ≥100 MW"]))
        view = c["Bitcoin mining — all sites"]
        self.assertEqual(len(view), 90)
        ids = {r["id"] for r in view}
        self.assertTrue(ids <= {r["id"] for r in c["Global — all sites"]})
        self.assertFalse(ids & {r["id"] for r in c["All sites"]})
        self.assertEqual(len(c["All sites"]), 459)
        massillon = next(r for r in view if r["id"] == "btc-bitdeer-massillon")
        self.assertEqual(location_label(massillon, "Bitcoin mining — all sites"), "Ohio, USA")
        jigmeling = next(r for r in view if r["id"] == "btc-bitdeer-jigmeling")
        self.assertEqual(location_label(jigmeling, "Bitcoin mining ≥100 MW"), "Bhutan")
        self.assertNotIn("state", jigmeling)

    def test_marker_types_cover_every_record(self):
        types = {marker_class(r) for r in self.catalogs["Global — all sites"]}
        self.assertTrue(types <= set(MARKER_COLORS))
        self.assertEqual(types - {"Other power"}, set(MARKER_COLORS) - {"Other power"})
        by_id = {r["id"]: r for r in self.catalogs["Global — all sites"]}
        self.assertEqual(marker_class(by_id["btc-cipher-odessa"]), "Bitcoin mining")
        self.assertEqual(marker_class(by_id["world-three-gorges-dam"]), "Renewable & storage")
        self.assertEqual(marker_class(by_id["world-barakah-nuclear-power-plant"]), "Nuclear power")
        self.assertEqual(marker_class(by_id["world-surgut-gres-2"]), "Fossil power")
        self.assertEqual(marker_class(by_id["world-bv-samsung-sds-gumi"]), "AI / data center")
        self.assertEqual(len(set(MARKER_COLORS.values())), len(MARKER_COLORS))

    def test_validation_rejects_bad_sites(self):
        good = dict(self.sites[0])
        with self.assertRaises(ValueError):
            _validate_mining_sites([dict(good, capacityMW=-1)])
        with self.assertRaises(ValueError):
            _validate_mining_sites([dict(good, article="https://example.com/")])
        with self.assertRaises(ValueError):
            _validate_mining_sites([dict(good, state=None)])
        with self.assertRaises(ValueError):
            _validate_mining_sites([dict(good, lon=None)])


if __name__ == "__main__":
    unittest.main()
