"""World layer: general-knowledge ≥1 GW plants and BitcoinVersus.tech-reported projects."""
import unittest

from energymap import (GLOBAL_VIEWS, US_VIEWS, VIEWS, US_COUNTRY, _validate_world_catalog,
                       build_catalogs, load_data, load_eia_catalog, load_project_localities,
                       load_mining_sites, load_world_catalog, location_label,
                       row_display_number, sort_catalog)


class WorldCatalogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plants, cls.projects = load_world_catalog()
        rankings, curated = load_data()
        cls.catalogs = build_catalogs(rankings, curated, load_eia_catalog(),
                                      load_project_localities(), (cls.plants, cls.projects),
                                      load_mining_sites())

    def test_world_layer_counts_and_identity(self):
        self.assertEqual(len(self.plants), 218)
        self.assertEqual(len(self.projects), 243)
        ids = [r["id"] for r in (*self.plants, *self.projects)]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertTrue(all(r["capacityMW"] >= 1000 for r in self.plants))
        self.assertNotIn(US_COUNTRY, {r["country"] for r in self.plants})
        # Reported U.S. developments are now intentionally included in the global layer.
        self.assertEqual(sum(r["country"] == US_COUNTRY for r in self.projects), 84)
        self.assertGreaterEqual(len({r["country"] for r in self.plants}), 45)
        self.assertEqual(self.plants[0]["name"], "Three Gorges Dam")

    def test_reported_projects_cite_bitcoinversus_and_never_invent_locations(self):
        for row in self.projects:
            self.assertTrue(row["article"].startswith("https://bitcoinversus.tech/"))
            if row["lat"] is None:
                self.assertIn("not plotted", row["locationPrecision"])
        unplotted = {r["country"] for r in self.projects if r["lat"] is None}
        self.assertTrue({"Qatar", "Ghana", "Guinea"} <= unplotted)
        self.assertEqual(len(unplotted), 36)
        self.assertEqual(sum(r["lat"] is None for r in self.projects), 67)

    def test_us_views_unchanged_and_global_views_add_world(self):
        c = self.catalogs
        self.assertEqual(VIEWS, (*GLOBAL_VIEWS, *US_VIEWS))
        self.assertEqual(len(c["All sites"]), 459)
        self.assertEqual(len(c["State rankings"]), 459)
        self.assertEqual(len(c["All ≥1 GW"]), 373)
        self.assertEqual(len(c["Global — all sites"]), 459 + 218 + 243 + 96)
        self.assertEqual(len(c["Global ≥1 GW"]), 373 + 218 + 24 + 4)
        self.assertEqual(len(c["Country rankings"]), len(c["Global — all sites"]))
        self.assertTrue(all(r["country"] == US_COUNTRY for r in c["All sites"]))
        world_ids = {r["id"] for r in (*c["World power plants"], *c["World reported projects"])}
        self.assertFalse(world_ids & {r["id"] for r in c["All sites"]})

    def test_country_ranks_and_location_labels(self):
        rows = self.catalogs["Country rankings"]
        china = sort_catalog([r for r in rows if r["country"] == "China"], "rank", False,
                             "Country rankings")
        self.assertEqual(china[0]["name"], "Three Gorges Dam")
        self.assertEqual(row_display_number(china[0], "Country rankings", 9), 1)
        us_top = min((r for r in rows if r["country"] == US_COUNTRY and r.get("countryRank")),
                     key=lambda r: r["countryRank"])
        self.assertEqual(us_top["countryRank"], 1)
        self.assertTrue(location_label(us_top, "Global — all sites").endswith(", USA"))
        self.assertEqual(location_label(us_top, "All sites"), us_top["state"])
        self.assertEqual(location_label(china[0], "Country rankings"), "China")

    def test_validation_rejects_bad_world_rows(self):
        good = dict(self.plants[0])
        with self.assertRaises(ValueError):
            _validate_world_catalog([[dict(good, capacityMW=900)]], [])
        with self.assertRaises(ValueError):
            _validate_world_catalog([[dict(good, country=US_COUNTRY)]], [])
        with self.assertRaises(ValueError):
            _validate_world_catalog([[dict(good, locationPrecision="exact")]], [])
        with self.assertRaises(ValueError):
            _validate_world_catalog([[good]], [dict(self.projects[0], article="https://example.com/")])
        with self.assertRaises(ValueError):
            _validate_world_catalog([[good]], [dict(self.projects[0], lat=None)])


if __name__ == "__main__":
    unittest.main()
