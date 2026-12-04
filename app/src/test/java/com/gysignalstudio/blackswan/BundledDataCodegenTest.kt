package com.gysignalstudio.blackswan

import com.gysignalstudio.blackswan.data.local.AssetDataLoader
import com.gysignalstudio.blackswan.data.local.MapEventGroupsSnapshot
import com.gysignalstudio.blackswan.data.local.SourceImportSnapshot
import com.gysignalstudio.blackswan.data.model.FuelRestrictionRegion
import com.gysignalstudio.blackswan.data.model.LossTotalsSnapshot
import com.gysignalstudio.blackswan.data.model.RegionAttackTotal
import com.gysignalstudio.blackswan.data.model.RegionAttackTotalsSnapshot
import com.gysignalstudio.blackswan.data.model.RegionalBudgetStress
import com.gysignalstudio.blackswan.data.model.SpecialOperationsSnapshot
import com.gysignalstudio.blackswan.data.remote.RemoteDataManifest
import com.gysignalstudio.blackswan.ui.screens.MapEventDto
import com.gysignalstudio.blackswan.ui.screens.MapMaritimeDto
import com.gysignalstudio.blackswan.ui.screens.MapRegionDto
import com.squareup.moshi.Moshi
import com.squareup.moshi.Types
import java.io.File
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * Every JSON model the app reads or writes has a generated (@JsonClass) adapter.
 *
 * Release builds are shrunk by R8, which renames fields, so reflection cannot map JSON
 * names there; the app's Moshi therefore has no reflective fallback. Without that fallback
 * Moshi refuses a Kotlin class that has no generated adapter, so building each adapter and
 * reading the bundled data below fails here, in a plain JVM test, instead of on a phone
 * (AssetDataLoader turns a parse error into a silently missing layer).
 */
class BundledDataCodegenTest {

    private val moshi = Moshi.Builder().build() // as in AssetDataLoader, RemoteDataSync, MapScreen

    private fun asset(name: String): String =
        listOf(File("src/main/assets", name), File("app/src/main/assets", name))
            .first { it.isFile }
            .readText()

    private inline fun <reified T> parse(name: String): T =
        requireNotNull(moshi.adapter(T::class.java).fromJson(asset(name))) { name }

    @Test
    fun `bundled events and their sources parse with generated adapters`() {
        val events = AssetDataLoader.parseEvents(asset(AssetDataLoader.EVENTS_ASSET))
        assertTrue("events: ${events.size}", events.size > 1000)
        assertTrue(events.all { it.id.isNotBlank() && it.titleUk.isNotBlank() })

        val sources = parse<SourceImportSnapshot>("wikipedia_citation_sources.json")
        assertEquals(sources.recordCount, sources.sources.size)
        assertTrue(sources.sources.all { it.sourceId.isNotBlank() })
    }

    @Test
    fun `bundled map layers parse with generated adapters`() {
        val groups = parse<MapEventGroupsSnapshot>("map_event_groups.json")
        assertEquals(groups.groupCount, groups.groups.size)
        assertTrue(groups.groups.all { it.eventIds.isNotEmpty() })

        val attacks = parse<RegionAttackTotalsSnapshot>("region_attack_totals_2026.json")
        assertTrue(attacks.regions.isNotEmpty())

        val special = parse<SpecialOperationsSnapshot>("special_events_2022_2025.json")
        assertTrue(special.operations.isNotEmpty())

        val losses = parse<LossTotalsSnapshot>("loss_totals.json")
        assertTrue(losses.totals.isNotEmpty())
    }

    @Test
    fun `models sent to the map page and the sync manifest have generated adapters`() {
        listOf(
            MapEventDto::class.java, MapRegionDto::class.java, MapMaritimeDto::class.java,
            RegionAttackTotal::class.java, FuelRestrictionRegion::class.java, RegionalBudgetStress::class.java,
        ).forEach { type ->
            moshi.adapter<List<Any>>(Types.newParameterizedType(List::class.java, type))
        }
        moshi.adapter(RemoteDataManifest::class.java)
    }
}
