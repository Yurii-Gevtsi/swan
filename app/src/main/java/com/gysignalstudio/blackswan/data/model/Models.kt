package com.gysignalstudio.blackswan.data.model

import androidx.room.Entity
import androidx.room.PrimaryKey

// --- ENUMS ---

enum class OsintCategory {
    INFRASTRUCTURE_DISRUPTION,
    FUEL_SUPPLY_DISRUPTION,
    REGIONAL_FISCAL_STRESS,
    LOGISTICS_PRESSURE,
    INDUSTRIAL_DISRUPTION,
    PUBLIC_CASUALTY_DOCUMENTATION,
    SANCTIONS_IMPACT,
    OFFICIAL_STATEMENT,
    ECONOMIC_INDICATOR_UPDATE,
    MARITIME_ASSET_DISRUPTION,
    MILITARY_ASSET_DISRUPTION,
    NAVAL_VESSEL_DAMAGE,
    NAVAL_VESSEL_LOSS,
    SHADOW_FLEET_DISRUPTION,
    SHADOW_FLEET_SANCTIONS,
    VESSEL_SEIZURE_OR_DETENTION,
    VESSEL_INSPECTION,
    VESSEL_FINE,
    VESSEL_DEREGISTRATION,
    PORT_LOGISTICS_DISRUPTION,
    ENERGY_EXPORT_DISRUPTION,
    CORRECTION,
    RETRACTION
}

enum class EventScope {
    TERRITORIAL_RUSSIA,
    MARITIME,
    PORT_INFRASTRUCTURE,
    ENERGY_EXPORT,
    SANCTIONS_ENFORCEMENT,
    LOGISTICS_ROUTE,
    MILITARY_ASSET,
    ECONOMIC_INDICATOR,
    REGIONAL_INDICATOR,
    GLOBAL_SHIPPING
}

enum class Theater {
    RUSSIA_INTERNAL,
    BLACK_SEA,
    AZOV_SEA,
    BALTIC_SEA,
    NORTH_SEA,
    CASPIAN_REGION,
    EUROPEAN_WATERS,
    INTERNATIONAL_WATERS,
    GLOBAL_SHIPPING,
    SANCTIONS_JURISDICTION,
    UNKNOWN_OR_GENERAL
}

enum class ActorAttribution {
    UKRAINIAN_DEFENSE_FORCES,
    UKRAINIAN_NAVY,
    SECURITY_SERVICE_OF_UKRAINE,
    UKRAINIAN_MILITARY_INTELLIGENCE,
    UNKNOWN_ACTOR,
    UNATTRIBUTED,
    SANCTIONS_AUTHORITY,
    EU_AUTHORITY,
    US_AUTHORITY,
    UK_AUTHORITY,
    LOCAL_GOVERNMENT,
    RUSSIAN_OFFICIAL_STATEMENT,
    NATURAL_OR_ACCIDENT_REPORTED
}

enum class VerificationStatus {
    OFFICIAL_CONFIRMED,
    INSTITUTIONAL_CONFIRMED,
    MULTI_SOURCE_CONFIRMED,
    OFFICIAL_STATEMENT_ONLY,
    MEDIA_REPORTED_WITH_OFFICIAL_REFERENCE,
    ECONOMIC_DATA_CONFIRMED,
    UPDATED,
    CORRECTED,
    RETRACTED
}

enum class Severity {
    LOW,
    MEDIUM,
    HIGH,
    SYSTEMIC,
    UNKNOWN
}

// --- ROOM ENTITIES ---

// Also the JSON record of osint_events.json: a generated adapter, so release builds
// (R8 renames fields) parse it exactly like debug builds.
@com.squareup.moshi.JsonClass(generateAdapter = true)
@Entity(tableName = "events")
data class EventEntity(
    @PrimaryKey val id: String,
    val status: String,
    val titleEn: String,
    val titleUk: String,
    val date: String, // YYYY-MM-DD
    val datePrecision: String, // DAY
    val category: String,
    val eventScope: String,
    val theater: String,
    val regionId: String?,
    val federalDistrictId: String?,
    val maritimeAreaId: String?,
    val sanctionsJurisdictionId: String?,
    val approximateLocationLabelEn: String,
    val approximateLocationLabelUk: String,
    val lat: Double,
    val lng: Double,
    val radiusKm: Int,
    val precision: String,
    val assetId: String?,
    val actor: String,
    val actorConfidence: String,
    val actorNote: String,
    val verificationStatus: String,
    val severity: String,
    val summaryEn: String,
    val summaryUk: String,
    val impactTags: String, // Comma separated
    val sources: String, // Comma separated source IDs
    val safetyNotes: String,
    val createdAt: String,
    val updatedAt: String
)

@Entity(tableName = "regions")
data class RegionEntity(
    @PrimaryKey val regionId: String,
    val nameEn: String,
    val nameUk: String,
    val nameRu: String,
    val federalDistrictId: String,
    val lat: Double,
    val lng: Double,
    val defaultRadiusKm: Int,
    val majorCities: String, // Comma separated
    val fuelStressStatus: String, // LOW, MEDIUM, HIGH
    val fiscalStressStatus: String, // LOW, MEDIUM, HIGH
    val infrastructureEventCount: Int,
    val eventCount: Int,
    val lastUpdated: String
)

@Entity(tableName = "maritime_areas")
data class MaritimeAreaEntity(
    @PrimaryKey val maritimeAreaId: String,
    val nameEn: String,
    val nameUk: String,
    val theater: String,
    val lat: Double,
    val lng: Double,
    val defaultRadiusKm: Int,
    val displayPrecision: String,
    val eventCount: Int,
    val assetEventsCount: Int,
    val sanctionsEventsCount: Int,
    val lastUpdated: String
)

@Entity(tableName = "sanctions_jurisdictions")
data class SanctionsJurisdictionEntity(
    @PrimaryKey val sanctionsJurisdictionId: String,
    val nameEn: String,
    val nameUk: String,
    val lat: Double,
    val lng: Double,
    val defaultRadiusKm: Int,
    val displayPrecision: String
)

@Entity(tableName = "maritime_assets")
data class MaritimeAssetEntity(
    @PrimaryKey val assetId: String,
    val assetName: String,
    val assetType: String,
    val assetFlag: String,
    val assetRole: String,
    val knownAliases: String,
    val status: String,
    val statusDate: String,
    val sources: String
)

// Also the JSON record of wikipedia_citation_sources.json (generated adapter, see EventEntity).
@com.squareup.moshi.JsonClass(generateAdapter = true)
@Entity(tableName = "sources")
data class SourceEntity(
    @PrimaryKey val sourceId: String,
    val sourceName: String,
    val publisher: String,
    val sourceType: String,
    val country: String,
    val language: String,
    val reliabilityScore: Int,
    val lastChecked: String,
    val usedInRecordsCount: Int,
    val sourceDescription: String,
    val allowedUse: String,
    val reliabilityNote: String,
    val sourceUrl: String
)

// Separate map layer for aggregate attack days by Russian region. This is
// intentionally not a Room entity: it is a compact, read-only map overlay.
@com.squareup.moshi.JsonClass(generateAdapter = true)
data class RegionAttackTotalDate(
    val date: String,
    val targetCount: Int,
    val objects: List<String>,
    val citationNumbers: List<Int>,
    val sourceRows: List<Int>,
    val objectsEn: List<String> = emptyList()
)

@com.squareup.moshi.JsonClass(generateAdapter = true)
data class RegionAttackTotal(
    val regionId: String,
    val regionNameUk: String,
    val regionNameEn: String,
    val iso: String,
    val lat: Double,
    val lng: Double,
    val attackCount: Int,
    val targetCount: Int,
    val dates: List<RegionAttackTotalDate>
)

@com.squareup.moshi.JsonClass(generateAdapter = true)
data class RegionAttackTotalsSnapshot(
    val schemaVersion: Int,
    val datasetId: String,
    val generatedAt: String,
    val sourceId: String,
    val sourceUrl: String,
    val metric: String,
    val metricDescriptionUk: String,
    val metricDescriptionEn: String,
    val regionCount: Int,
    val attackDayCount: Int,
    val targetRowCount: Int,
    val skippedRowsWithoutRussianRegion: Int,
    val regions: List<RegionAttackTotal>
)

@com.squareup.moshi.JsonClass(generateAdapter = true)
data class FuelRestrictionRegion(
    val regionId: String,
    val regionNameUk: String,
    val regionNameEn: String,
    val iso: String,
    val lat: Double,
    val lng: Double,
    val severity: Int,
    val statusUk: String,
    val statusEn: String,
    val gasolineLimitLiters: Double?,
    val dieselLimitLiters: Double?,
    val coverageUk: String,
    val coverageEn: String,
    val restrictionUk: String,
    val restrictionEn: String,
    val sourceUrl: String,
    /** Earlier states in date order; the last one is the current state (tools/record-economic-history.py). */
    val history: List<FuelRestrictionState> = emptyList()
)

/** A region's fuel-restriction state as recorded in the snapshot of [asOf]. */
@com.squareup.moshi.JsonClass(generateAdapter = true)
data class FuelRestrictionState(
    val asOf: String,
    val severity: Int,
    val statusUk: String = "",
    val statusEn: String = "",
    val gasolineLimitLiters: Double? = null,
    val dieselLimitLiters: Double? = null,
    val coverageUk: String = "",
    val coverageEn: String = "",
    val restrictionUk: String = "",
    val restrictionEn: String = "",
    val sourceUrl: String = ""
)

@com.squareup.moshi.JsonClass(generateAdapter = true)
data class FuelRestrictionsSnapshot(
    val schemaVersion: Int,
    val datasetId: String,
    val generatedAt: String,
    val asOf: String,
    val sourceName: String,
    val metric: String,
    val metricDescriptionEn: String,
    val regionCount: Int,
    val regions: List<FuelRestrictionRegion>
)

@com.squareup.moshi.JsonClass(generateAdapter = true)
data class RegionalBudgetStress(
    val regionId: String,
    val regionNameUk: String,
    val regionNameEn: String,
    val iso: String,
    val lat: Double,
    val lng: Double,
    val statusUk: String,
    val statusEn: String,
    val deficitMillionRub: Double?,
    val deficitPercentRevenue: Double,
    val ownRevenueBillionRub: Double?,
    val publicDebtJuneBillionRub: Double?,
    val publicDebtJanuaryBillionRub: Double?,
    val debtChangePercent: Double?,
    val descriptionUk: String,
    val descriptionEn: String,
    val budgetSourceUrl: String,
    val debtSourceUrl: String,
    /** Earlier states in date order; the last one is the current state (tools/record-economic-history.py). */
    val history: List<RegionalBudgetState> = emptyList()
)

/** A region's budget state as recorded in the snapshot of [asOf]. */
@com.squareup.moshi.JsonClass(generateAdapter = true)
data class RegionalBudgetState(
    val asOf: String,
    val statusUk: String = "",
    val statusEn: String = "",
    val deficitMillionRub: Double? = null,
    val deficitPercentRevenue: Double? = null,
    val ownRevenueBillionRub: Double? = null,
    val publicDebtJuneBillionRub: Double? = null,
    val publicDebtJanuaryBillionRub: Double? = null,
    val debtChangePercent: Double? = null,
    val descriptionUk: String = "",
    val descriptionEn: String = "",
    val budgetSourceUrl: String = "",
    val debtSourceUrl: String = ""
)

@com.squareup.moshi.JsonClass(generateAdapter = true)
data class RegionalBudgetStressSnapshot(
    val schemaVersion: Int,
    val datasetId: String,
    val generatedAt: String,
    val asOf: String,
    /** Date of the budget and debt figures; asOf is the date the reports were last checked. */
    val figuresAsOf: String? = null,
    val sourceName: String,
    val metric: String,
    val metricDescriptionEn: String,
    val regionCount: Int,
    val regions: List<RegionalBudgetStress>
)

@com.squareup.moshi.JsonClass(generateAdapter = true)
data class SpecialOperationMetric(
    val labelUk: String,
    val labelEn: String,
    val valueUk: String,
    val valueEn: String? = null
)

@com.squareup.moshi.JsonClass(generateAdapter = true)
data class SpecialOperationEntry(
    val id: String,
    val titleUk: String,
    val titleEn: String,
    val dateLabelUk: String,
    val dateLabelEn: String,
    val targetUk: String,
    val targetEn: String,
    val impactUk: String,
    val impactEn: String,
    val metrics: List<SpecialOperationMetric> = emptyList(),
    val detailsUk: List<String> = emptyList(),
    val detailsEn: List<String> = emptyList(),
    val sourceUrls: List<String> = emptyList()
)

@com.squareup.moshi.JsonClass(generateAdapter = true)
data class SpecialOperationsSnapshot(
    val schemaVersion: Int,
    val datasetId: String,
    val generatedAt: String,
    val descriptionUk: String,
    val descriptionEn: String = "",
    val operations: List<SpecialOperationEntry> = emptyList()
)

@com.squareup.moshi.JsonClass(generateAdapter = true)
data class LossTotalEntry(
    val key: String,
    val labelUk: String,
    val labelEn: String,
    val value: Long
)

@com.squareup.moshi.JsonClass(generateAdapter = true)
data class LossTotalsSnapshot(
    val schemaVersion: Int,
    val generatedAt: String,
    val asOfDateUk: String,
    val asOfDateEn: String,
    val sourceName: String,
    val sourceUrl: String,
    val totals: List<LossTotalEntry> = emptyList()
)

// --- SAMPLE DATA GENERATOR ---

object SampleOsintData {
    val sources = listOf(
        SourceEntity(
            sourceId = "source_rusi",
            sourceName = "RUSI Defense Analysis",
            publisher = "Royal United Services Institute",
            sourceType = "THINK_TANK",
            country = "United Kingdom",
            language = "en",
            reliabilityScore = 5,
            lastChecked = "2026-07-08",
            usedInRecordsCount = 4,
            sourceDescription = "Specialist research reports on military logistics and sanctions evasion tactics.",
            allowedUse = "Academic and documentary analysis reference only.",
            reliabilityNote = "Highest validation standards with verified field experts.",
            sourceUrl = "https://www.rusi.org"
        ),
        SourceEntity(
            sourceId = "source_bellingcat",
            sourceName = "Bellingcat OSINT",
            publisher = "Bellingcat Investigatives",
            sourceType = "INDEPENDENT_OSINT",
            country = "Netherlands",
            language = "en",
            reliabilityScore = 5,
            lastChecked = "2026-07-07",
            usedInRecordsCount = 3,
            sourceDescription = "Open source verification of shipping tracking records, satellite imagery, and public registries.",
            allowedUse = "Public documentary citations.",
            reliabilityNote = "Highly peer-reviewed multi-angle satellite and register triangulation.",
            sourceUrl = "https://www.bellingcat.com"
        ),
        SourceEntity(
            sourceId = "source_lloyds",
            sourceName = "Lloyd's List Intelligence",
            publisher = "Informa Maritime Intelligence",
            sourceType = "MARITIME_REGISTRY",
            country = "United Kingdom",
            language = "en",
            reliabilityScore = 5,
            lastChecked = "2026-07-09",
            usedInRecordsCount = 5,
            sourceDescription = "Global shipping registries, vessel tracking database, flag deregistrations, and ownership networks.",
            allowedUse = "Commercial and maritime regulatory research data.",
            reliabilityNote = "Definitive global authority for official vessel registration data.",
            sourceUrl = "https://lloydslist.maritimeintelligence.informa.com"
        ),
        SourceEntity(
            sourceId = "source_kse",
            sourceName = "KSE Institute Sanctions Group",
            publisher = "Kyiv School of Economics",
            sourceType = "ACADEMIC",
            country = "Ukraine",
            language = "en",
            reliabilityScore = 4,
            lastChecked = "2026-07-05",
            usedInRecordsCount = 4,
            sourceDescription = "Monitoring and analysis of Russian oil export cap enforcement and shadow fleet activity.",
            allowedUse = "Academic citation and public policy research.",
            reliabilityNote = "Rigorous data analysis of corporate structures and shipping registers.",
            sourceUrl = "https://kse.ua"
        ),
        SourceEntity(
            sourceId = "source_csis",
            sourceName = "CSIS Strategic Monitoring",
            publisher = "Center for Strategic and International Studies",
            sourceType = "THINK_TANK",
            country = "United States",
            language = "en",
            reliabilityScore = 5,
            lastChecked = "2026-07-06",
            usedInRecordsCount = 3,
            sourceDescription = "Analysis of strategic infrastructure resilience, refining capacity, and regional economic stress indicators.",
            allowedUse = "Strategic policy research citation.",
            reliabilityNote = "Highly authoritative geopolitical and economic research institution.",
            sourceUrl = "https://www.csis.org"
        ),
        SourceEntity(
            sourceId = "source_sbs_grouping_live",
            sourceName = "SBS Grouping Dashboard",
            publisher = "Unmanned Systems Forces of Ukraine",
            sourceType = "OFFICIAL_DASHBOARD",
            country = "Ukraine",
            language = "uk",
            reliabilityScore = 5,
            lastChecked = "2026-07-15",
            usedInRecordsCount = 2,
            sourceDescription = "Official SBS operational dashboard and monthly reporting hub.",
            allowedUse = "Official public reference.",
            reliabilityNote = "Primary official source for SBS operational summaries.",
            sourceUrl = "https://sbs-group.army/subdivision/usf_grouping/?period=monthly_7"
        ),
        SourceEntity(
            sourceId = "source_slovoidilo_shadowfleet_2026_07_15",
            sourceName = "Slovo i Dilo report on 20 shadow fleet vessels",
            publisher = "Slovo i Dilo",
            sourceType = "MEDIA_REPORT",
            country = "Ukraine",
            language = "uk",
            reliabilityScore = 4,
            lastChecked = "2026-07-15",
            usedInRecordsCount = 1,
            sourceDescription = "Media report citing SBS commander details on the Black Sea phase of operation MoLoCHKa.",
            allowedUse = "Public citation with attribution.",
            reliabilityNote = "Useful secondary source tied to official SBS attribution.",
            sourceUrl = "https://www.slovoidilo.ua/2026/07/15/novyna/bezpeka/sbs-urazyly-shhe-20-tinovyx-tankeriv-rf-chornomu-mori"
        ),
        SourceEntity(
            sourceId = "source_armyinform_shadowfleet_2026_07_09",
            sourceName = "ArmyInform report on Azov shadow fleet strikes",
            publisher = "ArmyInform",
            sourceType = "OFFICIAL_MEDIA",
            country = "Ukraine",
            language = "uk",
            reliabilityScore = 5,
            lastChecked = "2026-07-15",
            usedInRecordsCount = 1,
            sourceDescription = "Official military media reporting on SBS strikes against shadow fleet vessels in the Sea of Azov.",
            allowedUse = "Public citation with attribution.",
            reliabilityNote = "Official military media source with direct SBS framing.",
            sourceUrl = "https://armyinform.com.ua/2026/07/09/syly-oborony-vrazyly-14-suden-tinovogo-flotu-rf-v-azovskomu-mori/"
        ),
        SourceEntity(
            sourceId = "source_lb_shadowfleet_2026_07_15",
            sourceName = "LB.ua report on 136 shadow fleet vessels hit",
            publisher = "LB.ua",
            sourceType = "MEDIA_REPORT",
            country = "Ukraine",
            language = "uk",
            reliabilityScore = 4,
            lastChecked = "2026-07-15",
            usedInRecordsCount = 2,
            sourceDescription = "Media report summarizing cumulative SBS claims for operation MoLoCHKa across the Azov and Black Sea phases.",
            allowedUse = "Public citation with attribution.",
            reliabilityNote = "Secondary corroboration of aggregate totals.",
            sourceUrl = "https://lb.ua/society/2026/07/15/675707_sbs_urazili_20_pershih_tankeriv.html"
        ),
        SourceEntity(
            sourceId = "source_wiki_uav_strikes_2022_2025",
            sourceName = "Ukrainian Wikipedia UAV strikes table, 2022-2025",
            publisher = "Ukrainian Wikipedia",
            sourceType = "DISCOVERY_ONLY",
            country = "Ukraine",
            language = "uk",
            reliabilityScore = 2,
            lastChecked = "2026-07-15",
            usedInRecordsCount = 544,
            sourceDescription = "Discovery snapshot of all attack rows and citation notes from the linked Wikipedia article.",
            allowedUse = "Discovery and traceability only; verify against the cited note before treating as confirmed.",
            reliabilityNote = "Convenient index of public references, not a primary confirmation source.",
            sourceUrl = "https://uk.wikipedia.org/wiki/%D0%9F%D0%B5%D1%80%D0%B5%D0%BB%D1%96%D0%BA_%D0%B0%D1%82%D0%B0%D0%BA_%D0%91%D0%BF%D0%9B%D0%90_%D0%BF%D0%BE_%D1%80%D0%BE%D1%81%D1%96%D0%B9%D1%81%D1%8C%D0%BA%D0%B8%D1%85_%D1%86%D1%96%D0%BB%D1%8F%D1%85_(2022-2025)"
        ),
        SourceEntity(
            sourceId = "source_wiki_uav_strikes_2026",
            sourceName = "Ukrainian Wikipedia UAV strikes table, 2026",
            publisher = "Ukrainian Wikipedia",
            sourceType = "DISCOVERY_ONLY",
            country = "Ukraine",
            language = "uk",
            reliabilityScore = 2,
            lastChecked = "2026-07-15",
            usedInRecordsCount = 396,
            sourceDescription = "Discovery snapshot of all 2026 attack rows and citation notes from the linked Wikipedia article.",
            allowedUse = "Discovery and traceability only; verify against the cited note before treating as confirmed.",
            reliabilityNote = "Convenient index of public references, not a primary confirmation source.",
            sourceUrl = "https://uk.wikipedia.org/wiki/%D0%9F%D0%B5%D1%80%D0%B5%D0%BB%D1%96%D0%BA_%D0%B0%D1%82%D0%B0%D0%BA_%D0%91%D0%BF%D0%9B%D0%90_%D0%BF%D0%BE_%D1%80%D0%BE%D1%81%D1%96%D0%B9%D1%81%D1%8C%D0%BA%D0%B8%D1%85_%D1%86%D1%96%D0%BB%D1%8F%D1%85_(2026)"
        ),
        SourceEntity(
            sourceId = "source_wiki_special_events_crimean_bridge_2022",
            sourceName = "Wikipedia: Crimean Bridge explosion (2022)",
            publisher = "Ukrainian Wikipedia",
            sourceType = "DISCOVERY_ONLY",
            country = "Ukraine",
            language = "uk",
            reliabilityScore = 2,
            lastChecked = "2026-07-15",
            usedInRecordsCount = 1,
            sourceDescription = "Narrative event source for the first Crimean Bridge strike.",
            allowedUse = "Discovery and traceability only.",
            reliabilityNote = "Verify against the cited notes before treating as confirmed.",
            sourceUrl = "https://uk.wikipedia.org/wiki/%D0%92%D0%B8%D0%B1%D1%83%D1%85_%D0%BD%D0%B0_%D0%9A%D1%80%D0%B8%D0%BC%D1%81%D1%8C%D0%BA%D0%BE%D0%BC%D1%83_%D0%BC%D0%BE%D1%81%D1%82%D1%83_%282022%29"
        ),
        SourceEntity(
            sourceId = "source_wiki_special_events_crimean_bridge_2023",
            sourceName = "Wikipedia: Crimean Bridge explosion (2023)",
            publisher = "Ukrainian Wikipedia",
            sourceType = "DISCOVERY_ONLY",
            country = "Ukraine",
            language = "uk",
            reliabilityScore = 2,
            lastChecked = "2026-07-15",
            usedInRecordsCount = 1,
            sourceDescription = "Narrative event source for the second Crimean Bridge strike.",
            allowedUse = "Discovery and traceability only.",
            reliabilityNote = "Verify against the cited notes before treating as confirmed.",
            sourceUrl = "https://uk.wikipedia.org/wiki/%D0%92%D0%B8%D0%B1%D1%83%D1%85_%D0%BD%D0%B0_%D0%9A%D1%80%D0%B8%D0%BC%D1%81%D1%8C%D0%BA%D0%BE%D0%BC%D1%83_%D0%BC%D0%BE%D1%81%D1%82%D1%83_%282023%29"
        ),
        SourceEntity(
            sourceId = "source_wiki_special_events_crimean_bridge_2025",
            sourceName = "Wikipedia: Crimean Bridge explosion (2025)",
            publisher = "Ukrainian Wikipedia",
            sourceType = "DISCOVERY_ONLY",
            country = "Ukraine",
            language = "uk",
            reliabilityScore = 2,
            lastChecked = "2026-07-15",
            usedInRecordsCount = 1,
            sourceDescription = "Narrative event source for the third Crimean Bridge strike.",
            allowedUse = "Discovery and traceability only.",
            reliabilityNote = "Verify against the cited notes before treating as confirmed.",
            sourceUrl = "https://uk.wikipedia.org/wiki/%D0%92%D0%B8%D0%B1%D1%83%D1%85_%D0%BD%D0%B0_%D0%9A%D1%80%D0%B8%D0%BC%D1%81%D1%8C%D0%BA%D0%BE%D0%BC%D1%83_%D0%BC%D0%BE%D1%81%D1%82%D1%83_%282025%29"
        ),
        SourceEntity(
            sourceId = "source_wiki_special_events_a50_azov_2024",
            sourceName = "Wikipedia: A-50 over the Sea of Azov (2024)",
            publisher = "Ukrainian Wikipedia",
            sourceType = "DISCOVERY_ONLY",
            country = "Ukraine",
            language = "uk",
            reliabilityScore = 2,
            lastChecked = "2026-07-15",
            usedInRecordsCount = 1,
            sourceDescription = "Narrative event source for the A-50U and Il-22M losses.",
            allowedUse = "Discovery and traceability only.",
            reliabilityNote = "Verify against the cited notes before treating as confirmed.",
            sourceUrl = "https://uk.wikipedia.org/wiki/%D0%97%D0%BD%D0%B8%D1%89%D0%B5%D0%BD%D0%BD%D1%8F_%D0%90-50_%D0%BD%D0%B0%D0%B4_%D0%90%D0%B7%D0%BE%D0%B2%D1%81%D1%8C%D0%BA%D0%B8%D0%BC_%D0%BC%D0%BE%D1%80%D0%B5%D0%BC_%28%D1%81%D1%96%D1%87%D0%B5%D0%BD%D1%8C_2024%29"
        ),
        SourceEntity(
            sourceId = "source_wiki_special_events_russian_bridges_2025",
            sourceName = "Wikipedia: bridges destroyed in Russia (June 2025)",
            publisher = "Ukrainian Wikipedia",
            sourceType = "DISCOVERY_ONLY",
            country = "Ukraine",
            language = "uk",
            reliabilityScore = 2,
            lastChecked = "2026-07-15",
            usedInRecordsCount = 2,
            sourceDescription = "Narrative event source for the two bridge destructions in Bryansk and Kursk oblasts.",
            allowedUse = "Discovery and traceability only.",
            reliabilityNote = "Verify against the cited notes before treating as confirmed.",
            sourceUrl = "https://uk.wikipedia.org/wiki/%D0%9F%D1%96%D0%B4%D1%80%D0%B8%D0%B2%D0%B8_%D0%BC%D0%BE%D1%81%D1%82%D1%96%D0%B2_%D1%83_%D0%A0%D0%BE%D1%81%D1%96%D1%97_%28%D1%87%D0%B5%D1%80%D0%B2%D0%B5%D0%BD%D1%8C_2025%29"
        ),
        SourceEntity(
            sourceId = "source_wiki_special_events_operation_spiderweb_2025",
            sourceName = "Wikipedia: Operation Spiderweb",
            publisher = "Ukrainian Wikipedia",
            sourceType = "DISCOVERY_ONLY",
            country = "Ukraine",
            language = "uk",
            reliabilityScore = 2,
            lastChecked = "2026-07-15",
            usedInRecordsCount = 6,
            sourceDescription = "Narrative source for the five targeted airfields and aircraft loss ranges in Operation Spiderweb.",
            allowedUse = "Discovery and traceability only.",
            reliabilityNote = "Keep confirmed and claimed figures separate; verify against cited notes.",
            sourceUrl = "https://uk.wikipedia.org/wiki/%D0%9E%D0%BF%D0%B5%D1%80%D0%B0%D1%86%D1%96%D1%8F_%C2%AB%D0%9F%D0%B0%D0%B2%D1%83%D1%82%D0%B8%D0%BD%D0%B0%C2%BB"
        )
    )

    val regions = listOf(
        RegionEntity(
            regionId = "ru_rostov_oblast",
            nameEn = "Rostov Oblast",
            nameUk = "Ростовська область",
            nameRu = "Ростовская область",
            federalDistrictId = "ru_southern_federal_district",
            lat = 47.2,
            lng = 39.7,
            defaultRadiusKm = 100,
            majorCities = "Rostov-on-Don, Taganrog, Shakhty",
            fuelStressStatus = "HIGH",
            fiscalStressStatus = "MEDIUM",
            infrastructureEventCount = 4,
            eventCount = 5,
            lastUpdated = "2026-07-09"
        ),
        RegionEntity(
            regionId = "ru_krasnodar_krai",
            nameEn = "Krasnodar Krai",
            nameUk = "Краснодарський край",
            nameRu = "Краснодарский край",
            federalDistrictId = "ru_southern_federal_district",
            lat = 45.0,
            lng = 39.0,
            defaultRadiusKm = 120,
            majorCities = "Krasnodar, Sochi, Novorossiysk",
            fuelStressStatus = "MEDIUM",
            fiscalStressStatus = "LOW",
            infrastructureEventCount = 3,
            eventCount = 4,
            lastUpdated = "2026-07-08"
        ),
        RegionEntity(
            regionId = "ru_leningrad_oblast",
            nameEn = "Leningrad Oblast",
            nameUk = "Ленінградська область",
            nameRu = "Ленинградская область",
            federalDistrictId = "ru_northwestern_federal_district",
            lat = 59.9,
            lng = 31.0,
            defaultRadiusKm = 150,
            majorCities = "Gatchina, Vyborg, Ust-Luga",
            fuelStressStatus = "HIGH",
            fiscalStressStatus = "MEDIUM",
            infrastructureEventCount = 5,
            eventCount = 6,
            lastUpdated = "2026-07-09"
        ),
        RegionEntity(
            regionId = "ru_murmansk_oblast",
            nameEn = "Murmansk Oblast",
            nameUk = "Мурманська область",
            nameRu = "Мурманская область",
            federalDistrictId = "ru_northwestern_federal_district",
            lat = 68.9,
            lng = 33.0,
            defaultRadiusKm = 180,
            majorCities = "Murmansk, Severomorsk, Apatity",
            fuelStressStatus = "LOW",
            fiscalStressStatus = "HIGH",
            infrastructureEventCount = 1,
            eventCount = 2,
            lastUpdated = "2026-07-06"
        ),
        RegionEntity(
            regionId = "ru_belgorod_oblast",
            nameEn = "Belgorod Oblast",
            nameUk = "Бєлгородська область",
            nameRu = "Белгородская область",
            federalDistrictId = "ru_central_federal_district",
            lat = 50.6,
            lng = 36.6,
            defaultRadiusKm = 80,
            majorCities = "Belgorod, Stary Oskol",
            fuelStressStatus = "HIGH",
            fiscalStressStatus = "HIGH",
            infrastructureEventCount = 6,
            eventCount = 8,
            lastUpdated = "2026-07-09"
        ),
        RegionEntity(
            regionId = "ru_kursk_oblast",
            nameEn = "Kursk Oblast",
            nameUk = "Курська область",
            nameRu = "Курская область",
            federalDistrictId = "ru_central_federal_district",
            lat = 51.7,
            lng = 36.2,
            defaultRadiusKm = 80,
            majorCities = "Kursk, Zheleznogorsk",
            fuelStressStatus = "MEDIUM",
            fiscalStressStatus = "HIGH",
            infrastructureEventCount = 4,
            eventCount = 5,
            lastUpdated = "2026-07-08"
        ),
        RegionEntity(
            regionId = "ru_voronezh_oblast",
            nameEn = "Voronezh Oblast",
            nameUk = "Воронезька область",
            nameRu = "Воронежская область",
            federalDistrictId = "ru_central_federal_district",
            lat = 51.6,
            lng = 39.2,
            defaultRadiusKm = 100,
            majorCities = "Voronezh, Borisoglebsk",
            fuelStressStatus = "LOW",
            fiscalStressStatus = "MEDIUM",
            infrastructureEventCount = 2,
            eventCount = 3,
            lastUpdated = "2026-07-07"
        )
    )

    val maritimeAreas = listOf(
        MaritimeAreaEntity(
            maritimeAreaId = "black_sea_general",
            nameEn = "Black Sea",
            nameUk = "Чорне море",
            theater = "BLACK_SEA",
            lat = 43.5,
            lng = 34.0,
            defaultRadiusKm = 300,
            displayPrecision = "MARITIME_REGIONAL",
            eventCount = 6,
            assetEventsCount = 4,
            sanctionsEventsCount = 2,
            lastUpdated = "2026-07-09"
        ),
        MaritimeAreaEntity(
            maritimeAreaId = "azov_sea_general",
            nameEn = "Azov Sea",
            nameUk = "Азовське море",
            theater = "AZOV_SEA",
            lat = 46.0,
            lng = 37.0,
            defaultRadiusKm = 100,
            displayPrecision = "MARITIME_REGIONAL",
            eventCount = 3,
            assetEventsCount = 2,
            sanctionsEventsCount = 1,
            lastUpdated = "2026-07-08"
        ),
        MaritimeAreaEntity(
            maritimeAreaId = "baltic_sea_general",
            nameEn = "Baltic Sea",
            nameUk = "Балтійське море",
            theater = "BALTIC_SEA",
            lat = 56.0,
            lng = 19.0,
            defaultRadiusKm = 250,
            displayPrecision = "MARITIME_REGIONAL",
            eventCount = 5,
            assetEventsCount = 3,
            sanctionsEventsCount = 4,
            lastUpdated = "2026-07-09"
        ),
        MaritimeAreaEntity(
            maritimeAreaId = "north_sea_general",
            nameEn = "North Sea / Nord Stream Area",
            nameUk = "Північне море / Район Норд Стрім",
            theater = "NORTH_SEA",
            lat = 55.0,
            lng = 6.0,
            defaultRadiusKm = 300,
            displayPrecision = "MARITIME_REGIONAL",
            eventCount = 2,
            assetEventsCount = 1,
            sanctionsEventsCount = 2,
            lastUpdated = "2026-07-05"
        )
    )

    val sanctionsJurisdictions = listOf(
        SanctionsJurisdictionEntity(
            sanctionsJurisdictionId = "eu_general",
            nameEn = "European Union",
            nameUk = "Європейський Союз",
            lat = 50.0,
            lng = 10.0,
            defaultRadiusKm = 500,
            displayPrecision = "SANCTIONS_JURISDICTION"
        ),
        SanctionsJurisdictionEntity(
            sanctionsJurisdictionId = "uk_general",
            nameEn = "United Kingdom",
            nameUk = "Велика Британія",
            lat = 54.0,
            lng = -2.0,
            defaultRadiusKm = 300,
            displayPrecision = "SANCTIONS_JURISDICTION"
        ),
        SanctionsJurisdictionEntity(
            sanctionsJurisdictionId = "us_general",
            nameEn = "United States",
            nameUk = "Сполучені Штати",
            lat = 39.0,
            lng = -77.0,
            defaultRadiusKm = 1000,
            displayPrecision = "SANCTIONS_JURISDICTION"
        )
    )

    val maritimeAssets = listOf(
        MaritimeAssetEntity(
            assetId = "asset_ru_shadow_tanker_001",
            assetName = "Baltic Whisper",
            assetType = "OIL_TANKER",
            assetFlag = "GABON",
            assetRole = "ENERGY_EXPORT",
            knownAliases = "Whisper-1, Sea Runner",
            status = "SANCTIONED",
            statusDate = "2026-05-12",
            sources = "source_lloyds, source_kse"
        ),
        MaritimeAssetEntity(
            assetId = "asset_ru_shadow_tanker_002",
            assetName = "Andromeda Star",
            assetType = "SHADOW_FLEET_TANKER",
            assetFlag = "COOK_ISLANDS",
            assetRole = "ENERGY_EXPORT",
            knownAliases = "Andromeda, Star-X",
            status = "DETAINED",
            statusDate = "2026-06-20",
            sources = "source_lloyds, source_bellingcat"
        ),
        MaritimeAssetEntity(
            assetId = "asset_ru_navy_corvette_001",
            assetName = "Tsiklon",
            assetType = "MISSILE_CORVETTE",
            assetFlag = "RU",
            assetRole = "MILITARY_ASSET",
            knownAliases = "Karakurt-class 633",
            status = "CONFIRMED_DAMAGED",
            statusDate = "2026-05-19",
            sources = "source_rusi, source_bellingcat"
        )
    )

    val events = listOf(
        EventEntity(
            id = "event_20260709_ust_luga_001",
            status = "PUBLISHED",
            titleEn = "Refining Capacity Outage at Ust-Luga Oil Terminal",
            titleUk = "Аварійне відключення потужностей НПЗ на нафтовому терміналі Усть-Луга",
            date = "2026-07-09",
            datePrecision = "DAY",
            category = "ENERGY_EXPORT_DISRUPTION",
            eventScope = "ENERGY_EXPORT",
            theater = "RUSSIA_INTERNAL",
            regionId = "ru_leningrad_oblast",
            federalDistrictId = "ru_northwestern_federal_district",
            maritimeAreaId = null,
            sanctionsJurisdictionId = null,
            approximateLocationLabelEn = "Ust-Luga, Leningrad Oblast",
            approximateLocationLabelUk = "Усть-Луга, Ленінградська область",
            lat = 59.6,
            lng = 28.4,
            radiusKm = 50,
            precision = "REGION_LEVEL",
            assetId = null,
            actor = "NATURAL_OR_ACCIDENT_REPORTED",
            actorConfidence = "INSTITUTIONALLY_REPORTED",
            actorNote = "Attributed to operational failure after continuous technical stress.",
            verificationStatus = "MULTI_SOURCE_CONFIRMED",
            severity = "HIGH",
            summaryEn = "A critical distillation unit at the Ust-Luga Baltic export terminal experienced a sudden automatic shutdown. Satellite infrared monitoring confirmed a dramatic thermal reduction, indicating a complete halt in refining operations. Expected capacity impact is estimated at 150,000 barrels per day for at least 3 weeks.",
            summaryUk = "Критична установка дистиляції на балтійському експортному терміналі Усть-Луга зазнала раптового автоматичного зупинення. Супутниковий інфрачервоний моніторинг підтвердив різке термічне зниження, що вказує на повну зупинку нафтопереробних операцій. Очікуване зниження потужності оцінюється в 150 000 барелів на добу щонайменше на 3 тижні.",
            impactTags = "Refinery, Ust-Luga, Export Stop",
            sources = "source_csis, source_bellingcat",
            safetyNotes = "Location generalized. No exact coordinates. No operational or tactical military details.",
            createdAt = "2026-07-09T12:00:00Z",
            updatedAt = "2026-07-09T14:30:00Z"
        ),
        EventEntity(
            id = "event_20260708_baltic_whisper_sanction",
            status = "PUBLISHED",
            titleEn = "EU Shadow Fleet Sanctions Applied to Tanker Baltic Whisper",
            titleUk = "Санкції ЄС щодо 'тіньового флоту' застосовано до танкера Baltic Whisper",
            date = "2026-07-08",
            datePrecision = "DAY",
            category = "SHADOW_FLEET_SANCTIONS",
            eventScope = "SANCTIONS_ENFORCEMENT",
            theater = "EUROPEAN_WATERS",
            regionId = null,
            federalDistrictId = null,
            maritimeAreaId = "baltic_sea_general",
            sanctionsJurisdictionId = "eu_general",
            approximateLocationLabelEn = "Baltic Sea International Waters",
            approximateLocationLabelUk = "Міжнародні води Балтійського моря",
            lat = 55.8,
            lng = 15.4,
            radiusKm = 250,
            precision = "MARITIME_REGIONAL",
            assetId = "asset_ru_shadow_tanker_001",
            actor = "SANCTIONS_AUTHORITY",
            actorConfidence = "OFFICIALLY_CLAIMED",
            actorNote = "Formal EU Council designation targeting maritime insurance evasion networks.",
            verificationStatus = "OFFICIAL_CONFIRMED",
            severity = "SYSTEMIC",
            summaryEn = "The crude oil carrier Baltic Whisper (IMO 9123456) was officially added to the EU sanctions registry list. The vessel is documented to have engaged in dark-ship transshipments off the coast of Gotland, violating international maritime safety standards and price cap documentation rules. European ports are now prohibited from providing bunkering, tug, and classification services.",
            summaryUk = "Нафтовий танкер Baltic Whisper (IMO 9123456) був офіційно доданий до санкційного реєстру ЄС. Задокументовано, що судно здійснювало перевалку нафти з вимкненими транспондерами біля узбережжя Готланду, порушуючи міжнародні стандарти безпеки мореплавства та правила цінового ліміту. Європейським портам відтепер заборонено надавати бункерування, буксирування та послуги класифікації.",
            impactTags = "Sanctions, Shadow Fleet, Gabon Flag",
            sources = "source_lloyds, source_kse",
            safetyNotes = "Location generalized to regional maritime zone. No exact navigation details.",
            createdAt = "2026-07-08T09:00:00Z",
            updatedAt = "2026-07-08T10:15:00Z"
        ),
        EventEntity(
            id = "event_20260705_novorossiysk_berth_delay",
            status = "PUBLISHED",
            titleEn = "Severe Port Congestion and Loading Delays at Novorossiysk",
            titleUk = "Значне завантаження порту та затримки навантаження в Новоросійську",
            date = "2026-07-05",
            datePrecision = "DAY",
            category = "PORT_LOGISTICS_DISRUPTION",
            eventScope = "LOGISTICS_ROUTE",
            theater = "BLACK_SEA",
            regionId = "ru_krasnodar_krai",
            federalDistrictId = "ru_southern_federal_district",
            maritimeAreaId = "black_sea_general",
            sanctionsJurisdictionId = null,
            approximateLocationLabelEn = "Novorossiysk Maritime District",
            approximateLocationLabelUk = "Морський округ Новоросійська",
            lat = 44.7,
            lng = 37.8,
            radiusKm = 100,
            precision = "MARITIME_REGIONAL",
            assetId = null,
            actor = "NATURAL_OR_ACCIDENT_REPORTED",
            actorConfidence = "MEDIA_REPORTED_WITH_OFFICIAL_REFERENCE",
            actorNote = "Delayed commercial shipping bulletins list extreme anchorage wait times.",
            verificationStatus = "MULTI_SOURCE_CONFIRMED",
            severity = "MEDIUM",
            summaryEn = "AIS tracking logs show commercial oil tanker anchorage waiting times in Novorossiysk have increased from an average of 36 hours to over 9 days. This accumulation is caused by safety restrictions on tug operations and delayed regulatory clearances. Over 18 supertankers are currently waiting in international waters outside the loading zone.",
            summaryUk = "Журнали трекінгу AIS показують, що час очікування комерційних нафтових танкерів на якірній стоянці в Новоросійську зріс із середніх 36 годин до понад 9 днів. Ця затримка спричинена обмеженнями безпеки на буксирні операції та затримками митних погоджень. Понад 18 супертанкерів наразі очікують у міжнародних водах за межами зони навантаження.",
            impactTags = "Port Logistics, Novorossiysk, AIS Log",
            sources = "source_lloyds, source_rusi",
            safetyNotes = "Location generalized. Land coordinates of port are omitted. Representation remains purely maritime.",
            createdAt = "2026-07-05T14:00:00Z",
            updatedAt = "2026-07-05T18:20:00Z"
        ),
        EventEntity(
            id = "event_20260702_rostov_diesel_ration",
            status = "PUBLISHED",
            titleEn = "Regional Agricultural Fuel Allocation Caps in Rostov Oblast",
            titleUk = "Ліміти на розподіл дизельного палива для сільського господарства в Ростовській області",
            date = "2026-07-02",
            datePrecision = "DAY",
            category = "FUEL_SUPPLY_DISRUPTION",
            eventScope = "REGIONAL_INDICATOR",
            theater = "RUSSIA_INTERNAL",
            regionId = "ru_rostov_oblast",
            federalDistrictId = "ru_southern_federal_district",
            maritimeAreaId = null,
            sanctionsJurisdictionId = null,
            approximateLocationLabelEn = "Rostov Oblast Rural Districts",
            approximateLocationLabelUk = "Сільські райони Ростовської області",
            lat = 47.5,
            lng = 40.2,
            radiusKm = 100,
            precision = "REGION_LEVEL",
            assetId = null,
            actor = "LOCAL_GOVERNMENT",
            actorConfidence = "OFFICIALLY_CONFIRMED_BY_TARGET_STATE",
            actorNote = "Rostov regional agricultural ministry published guidelines limiting wholesale distribution.",
            verificationStatus = "ECONOMIC_DATA_CONFIRMED",
            severity = "MEDIUM",
            summaryEn = "Rostov regional authorities have instituted a strict fuel allocation schedule for agricultural enterprises. Wholesale diesel distribution is capped at 75% of previous monthly averages, citing logistics priorities and refinery maintenance in neighboring regions. Local farmers report acute price increases on unregulated secondary fuel markets.",
            summaryUk = "Ростовська регіональна влада запровадила жорсткий графік розподілу палива для сільськогосподарських підприємств. Оптові поставки дизельного палива обмежені 75% від попередніх середньомісячних обсягів через пріоритети військової логістики та технічне обслуговування НПЗ у сусідніх регіонах. Місцеві фермери повідомляють про різке зростання цін на нерегульованому вторинному ринку палива.",
            impactTags = "Agriculture, Rostov, Diesel Caps",
            sources = "source_csis, source_kse",
            safetyNotes = "This is an economic policy record. No military tactical locations are involved.",
            createdAt = "2026-07-02T08:00:00Z",
            updatedAt = "2026-07-03T11:00:00Z"
        ),
        EventEntity(
            id = "event_20260628_flag_deregistration_gabon",
            status = "PUBLISHED",
            titleEn = "Gabon Registry Deregisters Ten Russian Shadow Fleet Vessels",
            titleUk = "Реєстр Габону анулював реєстрацію десяти суден російського 'тіньового флоту'",
            date = "2026-06-28",
            datePrecision = "DAY",
            category = "VESSEL_DEREGISTRATION",
            eventScope = "SANCTIONS_ENFORCEMENT",
            theater = "GLOBAL_SHIPPING",
            regionId = null,
            federalDistrictId = null,
            maritimeAreaId = null,
            sanctionsJurisdictionId = null,
            approximateLocationLabelEn = "Global Shipping Registry Network",
            approximateLocationLabelUk = "Глобальна мережа суднових реєстрів",
            lat = 0.0,
            lng = 0.0,
            radiusKm = 1000,
            precision = "GLOBAL_SHIPPING_GENERAL",
            assetId = null,
            actor = "SANCTIONS_AUTHORITY",
            actorConfidence = "INSTITUTIONALLY_REPORTED",
            actorNote = "International maritime bureau registry bulletin update.",
            verificationStatus = "MULTI_SOURCE_CONFIRMED",
            severity = "HIGH",
            summaryEn = "Following diplomatic pressure from the G7 sanctions coalition, the Maritime Administration of Gabon officially withdrew flag registration from ten crude tankers owned by shadow companies exporting Russian oil. These vessels must secure alternative flags of convenience within 30 days or face port detentions worldwide.",
            summaryUk = "Після дипломатичного тиску з боку санкційної коаліції G7, Морська адміністрація Габону офіційно відкликала реєстрацію прапора у десяти танкерів для сирої нафти, що належать тіньовим компаніям, які експортують російську нафту. Судна мають знайти альтернативні прапори зручності протягом 30 днів, інакше їм загрожує арешт у портах по всьому світу.",
            impactTags = "Flag State, Gabon, Shipping Registers",
            sources = "source_lloyds, source_kse",
            safetyNotes = "Global regulatory event. No combat area locations are described.",
            createdAt = "2026-06-28T16:00:00Z",
            updatedAt = "2026-06-29T09:00:00Z"
        )
    )
}
