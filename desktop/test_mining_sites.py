"""Bitcoin mining layer: ≥100 MW sites reported on BitcoinVersus.tech."""
import unittest

from energymap import (CATEGORY_FILTERS, MINING_MIN_MW, US_COUNTRY, _validate_mining_sites,
                       build_catalogs, load_data, load_eia_catalog, load_mining_sites,
                       load_project_localities, load_world_catalog, location_label)


class MiningSiteTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sites = load_mining_sites()
        rankings, curated = load_data()
        cls.catalogs = build_catalogs(rankings, curated, load_eia_catalog(),
                                      load_project_localities(), load_world_catalog(), cls.sites)

    def test_every_site_is_sourced_and_at_least_100_mw(self):
        self.assertEqual(len(self.sites), 24)
        self.assertIn("Bitcoin mining", CATEGORY_FILTERS)
        for row in self.sites:
            self.assertGreaterEqual(row["capacityMW"], MINING_MIN_MW)
            self.assertTrue(row["article"].startswith("https://bitcoinversus.tech/"))
            self.assertEqual(row["recordType"], "Bitcoin mining")
            if row["country"] == US_COUNTRY:
                self.assertTrue(row["state"])
        self.assertEqual({r["id"] for r in self.sites if r["lat"] is None},
                         {"btc-bitmain-baohui", "btc-west-data-ethiopia"})
        self.assertEqual(self.sites[0]["name"], "MARA Matagorda County campus")

    def test_mining_view_is_global_only(self):
        c = self.catalogs
        view = c["Bitcoin mining ≥100 MW"]
        self.assertEqual(len(view), 24)
        ids = {r["id"] for r in view}
        self.assertTrue(ids <= {r["id"] for r in c["Global — all sites"]})
        self.assertFalse(ids & {r["id"] for r in c["All sites"]})
        self.assertEqual(len(c["All sites"]), 459)
        massillon = next(r for r in view if r["id"] == "btc-bitdeer-massillon")
        self.assertEqual(location_label(massillon, "Bitcoin mining ≥100 MW"), "Ohio, USA")
        jigmeling = next(r for r in view if r["id"] == "btc-bitdeer-jigmeling")
        self.assertEqual(location_label(jigmeling, "Bitcoin mining ≥100 MW"), "Bhutan")
        self.assertNotIn("state", jigmeling)

    def test_validation_rejects_small_or_unsourced_sites(self):
        good = dict(self.sites[0])
        with self.assertRaises(ValueError):
            _validate_mining_sites([dict(good, capacityMW=99)])
        with self.assertRaises(ValueError):
            _validate_mining_sites([dict(good, article="https://example.com/")])
        with self.assertRaises(ValueError):
            _validate_mining_sites([dict(good, state=None)])
        with self.assertRaises(ValueError):
            _validate_mining_sites([dict(good, lon=None)])


if __name__ == "__main__":
    unittest.main()
