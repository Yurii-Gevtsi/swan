package com.gysignalstudio.blackswan

import com.gysignalstudio.blackswan.data.model.FuelRestrictionsSnapshot
import com.gysignalstudio.blackswan.data.model.RegionalBudgetStressSnapshot
import com.squareup.moshi.Moshi
import com.squareup.moshi.kotlin.reflect.KotlinJsonAdapterFactory
import java.io.File
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * The fuel and budget layers as the app reads them (same Moshi setup as AssetDataLoader).
 * AssetDataLoader returns null on a parse error, so a layer the model cannot read would
 * silently vanish from the map: these tests read the bundled files themselves.
 */
class EconomicLayersParseTest {

    private val moshi = Moshi.Builder().addLast(KotlinJsonAdapterFactory()).build()

    private fun asset(name: String): String =
        listOf(File("src/main/assets", name), File("app/src/main/assets", name))
            .first { it.isFile }
            .readText()

    @Test
    fun `bundled fuel layer parses with every region's history`() {
        val snapshot = moshi.adapter(FuelRestrictionsSnapshot::class.java)
            .fromJson(asset("fuel_shortage_regions_2026.json"))!!

        assertEquals(83, snapshot.regions.size)
        snapshot.regions.forEach { region ->
            assertTrue("${region.iso}: history", region.history.isNotEmpty())
            val dates = region.history.map { it.asOf }
            assertEquals("${region.iso}: history in date order", dates.sorted(), dates)
            assertTrue("${region.iso}: history after asOf", dates.last() <= snapshot.asOf)
            region.history.forEach { assertTrue("${region.iso}: severity", it.severity in 0..4) }
        }
    }

    @Test
    fun `bundled budget layer parses with the figures date and every region's history`() {
        val snapshot = moshi.adapter(RegionalBudgetStressSnapshot::class.java)
            .fromJson(asset("regional_budget_stress_2026.json"))!!

        assertEquals(83, snapshot.regions.size)
        assertTrue("figuresAsOf", snapshot.figuresAsOf.orEmpty().length == 10)
        assertTrue("figuresAsOf after asOf", snapshot.figuresAsOf!! <= snapshot.asOf)
        snapshot.regions.forEach { region ->
            assertTrue("${region.iso}: history", region.history.isNotEmpty())
            assertTrue("${region.iso}: history after asOf", region.history.last().asOf <= snapshot.asOf)
        }
    }

    @Test
    fun `layers published before the history still parse`() {
        val fuel = moshi.adapter(FuelRestrictionsSnapshot::class.java).fromJson(
            """
            {"schemaVersion": 1, "datasetId": "fuel", "generatedAt": "2026-07-17T00:00:00Z",
             "asOf": "2026-07-17", "sourceName": "s", "metric": "m", "metricDescriptionEn": "d",
             "regionCount": 1, "regions": [{
               "regionId": "indicator_ru_len", "regionNameUk": "Ленінградська область",
               "regionNameEn": "Leningrad", "iso": "RU-LEN", "lat": 59.9, "lng": 31.8,
               "severity": 3, "statusUk": "s", "statusEn": "s", "gasolineLimitLiters": 30,
               "dieselLimitLiters": null, "coverageUk": "c", "coverageEn": "c",
               "restrictionUk": "r", "restrictionEn": "r", "sourceUrl": "https://example.org"}]}
            """.trimIndent()
        )!!
        assertTrue(fuel.regions.single().history.isEmpty())

        val budget = moshi.adapter(RegionalBudgetStressSnapshot::class.java).fromJson(
            """
            {"schemaVersion": 1, "datasetId": "budget", "generatedAt": "2026-06-01T00:00:00Z",
             "asOf": "2026-06-01", "sourceName": "s", "metric": "m", "metricDescriptionEn": "d",
             "regionCount": 1, "regions": [{
               "regionId": "indicator_ru_vor", "regionNameUk": "Воронезька область",
               "regionNameEn": "Voronezh", "iso": "RU-VOR", "lat": 51.1, "lng": 40.0,
               "statusUk": "s", "statusEn": "Surplus", "deficitMillionRub": null,
               "deficitPercentRevenue": 0.0, "ownRevenueBillionRub": 78.7,
               "publicDebtJuneBillionRub": 21.4, "publicDebtJanuaryBillionRub": 26.0,
               "debtChangePercent": -17.7, "descriptionUk": "d", "descriptionEn": "d",
               "budgetSourceUrl": "https://example.org", "debtSourceUrl": "https://example.org"}]}
            """.trimIndent()
        )!!
        assertNull(budget.figuresAsOf)
        assertTrue(budget.regions.single().history.isEmpty())
    }
}
