package com.gysignalstudio.blackswan.ui.screens

import androidx.compose.animation.*
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.gestures.detectHorizontalDragGestures
import androidx.compose.foundation.gestures.detectTapGestures
import androidx.compose.foundation.gestures.rememberTransformableState
import androidx.compose.foundation.gestures.transformable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.graphics.luminance
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalUriHandler
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.compose.ui.window.Dialog
import android.app.Activity
import android.annotation.SuppressLint
import android.webkit.WebChromeClient
import android.webkit.WebView
import android.webkit.WebViewClient
import androidx.compose.ui.viewinterop.AndroidView
import coil.compose.AsyncImage
import org.json.JSONArray
import com.squareup.moshi.Moshi
import com.squareup.moshi.Types
import com.squareup.moshi.kotlin.reflect.KotlinJsonAdapterFactory
import com.gysignalstudio.blackswan.data.local.AssetDataLoader
import com.gysignalstudio.blackswan.data.local.MapEventGroupDefinition
import com.gysignalstudio.blackswan.data.local.MapEventGroupsSnapshot
import com.gysignalstudio.blackswan.data.model.EventEntity
import com.gysignalstudio.blackswan.data.model.RegionEntity
import com.gysignalstudio.blackswan.data.model.MaritimeAreaEntity
import com.gysignalstudio.blackswan.data.model.RegionAttackTotal
import com.gysignalstudio.blackswan.data.model.RegionAttackTotalsSnapshot
import com.gysignalstudio.blackswan.data.model.FuelRestrictionRegion
import com.gysignalstudio.blackswan.data.model.FuelRestrictionsSnapshot
import com.gysignalstudio.blackswan.data.model.FuelRestrictionState
import com.gysignalstudio.blackswan.data.model.RegionalBudgetStress
import com.gysignalstudio.blackswan.data.model.RegionalBudgetStressSnapshot
import com.gysignalstudio.blackswan.ads.AdMobBanner
import com.gysignalstudio.blackswan.ads.AdMobManager
import com.gysignalstudio.blackswan.ui.viewmodel.OsintViewModel
import com.gysignalstudio.blackswan.ui.viewmodel.Day
import com.gysignalstudio.blackswan.ui.viewmodel.PeriodFilter
import com.gysignalstudio.blackswan.ui.viewmodel.label
import com.gysignalstudio.blackswan.ui.viewmodel.monthName
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.suspendCancellableCoroutine
import kotlinx.coroutines.withContext
import kotlin.math.sqrt
import kotlin.coroutines.resume

private const val MAP_EVENT_CHUNK_SIZE = 75
private const val SHOW_SCREENSHOT_ADS = true

private enum class RegionalLayer { NONE, FUEL_RESTRICTIONS, BUDGET_STRESS }

private enum class AzovVesselType(val titleUk: String, val titleEn: String) {
    TANKER("Танкери", "Tankers"),
    NAVAL("Бойові судна", "Naval vessels"),
    SHADOW("Тіньовий флот", "Shadow fleet")
}

private val tankerTitleEn = Regex("""\btankers?\b""", RegexOption.IGNORE_CASE)
private val tankerTitleUk = Regex("танкер|газовоз", RegexOption.IGNORE_CASE)

internal const val SANCTIONS_MARKER_ASSET = "map_marker_sanctions.png"
private val sanctionsCategories = setOf(
    "SANCTIONS_IMPACT", "SHADOW_FLEET_SANCTIONS", "VESSEL_SEIZURE_OR_DETENTION",
    "VESSEL_DEREGISTRATION", "VESSEL_INSPECTION", "VESSEL_FINE"
)

/** The earliest year in the event data (February 2022). */
private const val FIRST_DATA_YEAR = 2022

internal fun EventEntity.isSanctionsAction(): Boolean =
    eventScope == "SANCTIONS_ENFORCEMENT" || category in sanctionsCategories

private data class MapMarkerGroup(
    val id: String,
    val representative: EventEntity,
    val occurrences: List<EventEntity>,
    val records: List<EventEntity> = occurrences,
    val isCountAggregate: Boolean = false,
    val reportedVesselCount: Int? = null,
    val reportSourceUrl: String? = null,
    val reportNoteUk: String? = null,
    val reportNoteEn: String? = null,
    val groupingBasis: String? = null,
    val markerIcon: String? = null,
    val allRecordsVisible: Boolean = true,
    val azovVesselType: AzovVesselType? = null,
    val azovDailyReports: List<MapMarkerGroup> = emptyList()
) {
    /** Curated type and topic groups hold different objects, so they count records, not dates. */
    val countsRecords: Boolean get() = groupingBasis == "curated_type" || groupingBasis == "curated_topic"

    val hitCount: Int get() = when {
        azovVesselType != null -> records.size
        allRecordsVisible -> reportedVesselCount ?: occurrences.size
        else -> occurrences.size
    }
}

private fun MapMarkerGroup.azovType(): AzovVesselType? {
    if (representative.isSanctionsAction()) return null
    if (records.any { it.maritimeAreaId != "azov_sea_general" }) return null
    if (isCountAggregate) {
        return AzovVesselType.SHADOW.takeIf { representative.titleEn.endsWith(" · Sea of Azov") }
    }
    return when (representative.category) {
        "SHADOW_FLEET_DISRUPTION", "MARITIME_ASSET_DISRUPTION", "NAVAL_VESSEL_DAMAGE", "NAVAL_VESSEL_LOSS" -> when {
            tankerTitleEn.containsMatchIn(representative.titleEn) ||
                tankerTitleUk.containsMatchIn(representative.titleUk) -> AzovVesselType.TANKER
            representative.category == "SHADOW_FLEET_DISRUPTION" -> AzovVesselType.SHADOW
            representative.eventScope == "MILITARY_ASSET" ||
                representative.category.startsWith("NAVAL_VESSEL_") -> AzovVesselType.NAVAL
            else -> null
        }
        else -> null
    }
}

private fun eventTitleScore(event: EventEntity): Int =
    event.titleUk.length * 2 + event.titleEn.length + event.sources.count { it == ',' }

private fun markerOccurrences(records: List<EventEntity>, countsRecords: Boolean): List<EventEntity> =
    if (countsRecords) {
        records.sortedByDescending(EventEntity::date)
    } else {
        records.groupBy(EventEntity::date).values
            .map { sameDay -> sameDay.maxBy(::eventTitleScore) }
            .sortedByDescending(EventEntity::date)
    }

private fun buildMapMarkerGroups(
    events: List<EventEntity>,
    definitions: List<MapEventGroupDefinition>
): List<MapMarkerGroup> {
    val eventsById = events.associateBy(EventEntity::id)
    val consumedIds = mutableSetOf<String>()
    val groups = definitions.mapNotNull { definition ->
        val visibleEvents = definition.eventIds.mapNotNull(eventsById::get)
        if (visibleEvents.isEmpty()) return@mapNotNull null
        consumedIds += visibleEvents.map(EventEntity::id)
        // Period reports and their derived placeholders remain searchable in the library.
        if (definition.aggregationType == "PERIOD_REPORT") return@mapNotNull null
        val isCountAggregate = definition.aggregationType == "VESSEL_DAY"
        val representativeSource = eventsById[definition.representativeEventId] ?: visibleEvents.maxBy(::eventTitleScore)
        val representative = representativeSource.copy(
            titleUk = definition.titleUk,
            titleEn = definition.titleEn,
            lat = definition.lat,
            lng = definition.lng
        )
        val countsRecords = definition.groupingBasis == "curated_type" || definition.groupingBasis == "curated_topic"
        val occurrences = markerOccurrences(visibleEvents, countsRecords)
        MapMarkerGroup(
            id = definition.id,
            representative = representative,
            occurrences = occurrences,
            records = visibleEvents,
            isCountAggregate = isCountAggregate,
            reportedVesselCount = definition.reportedVesselCount,
            reportSourceUrl = definition.reportSourceUrl,
            reportNoteUk = definition.reportNoteUk,
            reportNoteEn = definition.reportNoteEn,
            groupingBasis = definition.groupingBasis,
            markerIcon = definition.markerIcon,
            allRecordsVisible = visibleEvents.size == definition.eventIds.size
        )
    }.toMutableList()

    events.asSequence()
        .filterNot { it.id in consumedIds }
        .forEach { event ->
            groups += MapMarkerGroup(
                id = "map_group_${event.id}",
                representative = event,
                occurrences = listOf(event)
            )
        }
    val byAzovType = groups.flatMap { group ->
        val (azov, elsewhere) = group.records.partition { it.maritimeAreaId == "azov_sea_general" }
        if (group.isCountAggregate || azov.isEmpty() || elsewhere.isEmpty()) return@flatMap listOf(group)
        val azovGroup = group.copy(
            representative = azov.maxBy(::eventTitleScore),
            records = azov
        )
        if (azovGroup.azovType() == null) return@flatMap listOf(group)
        listOf(
            azovGroup,
            group.copy(
                representative = elsewhere.maxBy(::eventTitleScore),
                occurrences = markerOccurrences(elsewhere, group.countsRecords),
                records = elsewhere
            )
        )
    }.groupBy { it.azovType() }
    return byAzovType[null].orEmpty() + AzovVesselType.entries.mapNotNull { type ->
        val members = byAzovType[type] ?: return@mapNotNull null
        val records = members.flatMap { it.records }.sortedByDescending(EventEntity::date)
        MapMarkerGroup(
            id = "azov_vessels_${type.name.lowercase()}",
            representative = records.first().copy(
                titleUk = "${type.titleUk} · Азовське море",
                titleEn = "${type.titleEn} · Sea of Azov",
                lat = 46.15,
                lng = 36.45
            ),
            occurrences = records,
            azovVesselType = type,
            azovDailyReports = members.filter { it.isCountAggregate }
        )
    }
}

private fun String.escapeForSingleQuotedJavaScript(): String =
    replace("\\", "\\\\")
        .replace("'", "\\'")
        .replace("\r", "\\r")
        .replace("\n", "\\n")
        .replace("\u2028", "\\u2028")
        .replace("\u2029", "\\u2029")

private suspend fun WebView.evaluateJavaScriptAndWait(script: String) {
    suspendCancellableCoroutine { continuation ->
        evaluateJavascript(script) {
            if (continuation.isActive) continuation.resume(Unit)
        }
    }
}

private fun formatIndicatorNumber(value: Double): String =
    if (value % 1.0 == 0.0) value.toInt().toString() else "%.1f".format(java.util.Locale.US, value)

private val brokenEncodingMarkers = listOf(
    "\u0420\u00A0",
    "\u0420\u2019",
    "\u0420\u040B",
    "\u0420\u045F",
    "\u0421\u2013",
    "\u0432\u0402",
    "Рџ",
    "Рњ",
    "Р†",
    "РЎ",
    "СЃ",
    "С–",
    "вЂ",
)

private fun String.hasBrokenEncoding(): Boolean =
    brokenEncodingMarkers.any(::contains)

private fun localizedText(isUk: Boolean, uk: String, en: String): String =
    if (isUk && uk.isNotBlank() && !uk.hasBrokenEncoding()) uk else en

@Composable
private fun IndicatorRow(label: String, value: String) {
    Row(modifier = Modifier.fillMaxWidth().padding(top = 6.dp), verticalAlignment = Alignment.Top) {
        Text(label, color = MaterialTheme.colorScheme.onSurfaceVariant, fontSize = 11.sp, modifier = Modifier.weight(1f))
        Text(value, color = MaterialTheme.colorScheme.onSurface, fontSize = 12.sp, fontWeight = FontWeight.SemiBold, textAlign = TextAlign.End, modifier = Modifier.weight(1f))
    }
}

@Composable
private fun RegionalIndicatorCard(
    title: String,
    metric: String,
    metricLabel: String,
    accent: Color,
    adsDisabled: Boolean,
    adsReady: Boolean,
    sourceUrl: String,
    sourceLabel: String,
    uriHandler: androidx.compose.ui.platform.UriHandler,
    content: @Composable ColumnScope.() -> Unit
) {
    Card(
        colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surface),
        modifier = Modifier
            .fillMaxWidth()
            .padding(horizontal = 16.dp, vertical = if (adsDisabled || !adsReady) 16.dp else 104.dp)
            .border(1.dp, accent, RoundedCornerShape(12.dp)),
        shape = RoundedCornerShape(12.dp)
    ) {
        Column(modifier = Modifier.padding(16.dp).heightIn(max = 390.dp).verticalScroll(rememberScrollState())) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Column(modifier = Modifier.weight(1f)) {
                    Text(title, color = MaterialTheme.colorScheme.onSurface, fontSize = 16.sp, fontWeight = FontWeight.Bold)
                    Text(metricLabel, color = MaterialTheme.colorScheme.onSurfaceVariant, fontSize = 11.sp)
                }
                Text(metric, color = accent, fontSize = 28.sp, fontWeight = FontWeight.Bold)
            }
            content()
            Text(
                text = sourceLabel,
                color = Color(0xFF60A5FA),
                fontSize = 11.sp,
                modifier = Modifier.clickable { uriHandler.openUri(sourceUrl) }.padding(top = 12.dp)
            )
        }
    }
}

/** One earlier state of a region in an economic layer, as the region card lists it. */
private data class RegionHistoryLine(val date: String, val headline: String, val details: String, val sourceUrl: String)

/** The region's earlier recorded states, latest first, like the dates of the attack-totals card. */
@Composable
private fun RegionHistorySection(
    isUk: Boolean,
    lines: List<RegionHistoryLine>,
    uriHandler: androidx.compose.ui.platform.UriHandler
) {
    if (lines.isEmpty()) return
    Text(
        text = if (isUk) "Історія" else "History",
        color = MaterialTheme.colorScheme.onSurface,
        fontSize = 13.sp,
        fontWeight = FontWeight.Bold,
        modifier = Modifier.padding(top = 14.dp)
    )
    lines.forEach { line ->
        Column(modifier = Modifier.padding(vertical = 4.dp)) {
            Text(
                text = if (line.headline.isBlank()) line.date else "${line.date}  ${line.headline}",
                color = MaterialTheme.colorScheme.onSurface,
                fontSize = 12.sp,
                fontWeight = FontWeight.SemiBold
            )
            if (line.details.isNotBlank()) {
                Text(line.details, color = MaterialTheme.colorScheme.onSurfaceVariant, fontSize = 11.sp)
            }
            if (line.sourceUrl.isNotBlank()) {
                Text(
                    text = if (isUk) "Джерело" else "Source",
                    color = Color(0xFF60A5FA),
                    fontSize = 11.sp,
                    modifier = Modifier.clickable { uriHandler.openUri(line.sourceUrl) }.padding(top = 2.dp)
                )
            }
        }
    }
}

private fun fuelHistoryHeadline(state: FuelRestrictionState, isUk: Boolean): String {
    val parts = mutableListOf(if (isUk) "індекс ${state.severity}" else "severity ${state.severity}")
    state.gasolineLimitLiters?.let { parts += if (isUk) "бензин ${it.toInt()} л" else "gasoline ${it.toInt()} L" }
    state.dieselLimitLiters?.let { parts += if (isUk) "дизель ${it.toInt()} л" else "diesel ${it.toInt()} L" }
    return parts.joinToString(" · ")
}

@Composable
private fun DismissibleBottomPanel(
    dismissKey: Any,
    modifier: Modifier = Modifier,
    onDismiss: () -> Unit,
    content: @Composable BoxScope.() -> Unit
) {
    val panelOffsetX = remember(dismissKey) { androidx.compose.animation.core.Animatable(0f) }
    val dismissScope = rememberCoroutineScope()
    Box(
        modifier = modifier
            .graphicsLayer {
                translationX = panelOffsetX.value
                alpha = 1f - (kotlin.math.abs(panelOffsetX.value) / size.width.coerceAtLeast(1f))
            }
            .pointerInput(dismissKey) {
                val dismissThreshold = size.width * 0.3f
                detectHorizontalDragGestures(
                    onDragEnd = {
                        if (kotlin.math.abs(panelOffsetX.value) > dismissThreshold) {
                            val target = if (panelOffsetX.value > 0) size.width.toFloat() else -size.width.toFloat()
                            dismissScope.launch {
                                panelOffsetX.animateTo(target, androidx.compose.animation.core.tween(150))
                                onDismiss()
                            }
                        } else {
                            dismissScope.launch { panelOffsetX.animateTo(0f) }
                        }
                    },
                    onDragCancel = {
                        dismissScope.launch { panelOffsetX.animateTo(0f) }
                    }
                ) { change, dragAmount ->
                    change.consume()
                    dismissScope.launch { panelOffsetX.snapTo(panelOffsetX.value + dragAmount) }
                }
            }
    ) {
        content()
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun MapScreen(
    viewModel: OsintViewModel,
    onNavigateToEventDetails: () -> Unit
) {
    val density = androidx.compose.ui.platform.LocalDensity.current.density
    val language by viewModel.selectedLanguage.collectAsState()
    val isUk = language == "uk"

    val events by viewModel.filteredEvents.collectAsState()
    val regions by viewModel.allRegions.collectAsState()
    val maritimeAreas by viewModel.allMaritimeAreas.collectAsState()

    val adsDisabled by viewModel.adsDisabled.collectAsState()
    val adsReady by AdMobManager.adsReady.collectAsState()
    val searchQuery by viewModel.searchQuery.collectAsState()

    var showAttackTotals by remember { mutableStateOf(false) }
    var regionalLayer by remember { mutableStateOf(RegionalLayer.NONE) }
    var selectedAttackTotalRegionId by remember { mutableStateOf<String?>(null) }
    var selectedFuelRegionId by remember { mutableStateOf<String?>(null) }
    var selectedBudgetRegionId by remember { mutableStateOf<String?>(null) }
    var attackTotalsSnapshot by remember { mutableStateOf<RegionAttackTotalsSnapshot?>(null) }
    var fuelRestrictionsSnapshot by remember { mutableStateOf<FuelRestrictionsSnapshot?>(null) }
    var regionalBudgetStressSnapshot by remember { mutableStateOf<RegionalBudgetStressSnapshot?>(null) }
    var mapEventGroupsSnapshot by remember { mutableStateOf<MapEventGroupsSnapshot?>(null) }
    var selectedMapGroupId by remember { mutableStateOf<String?>(null) }
    val selectedEventIcon by viewModel.selectedEventIcon.collectAsState()
    val activePeriod by viewModel.selectedPeriod.collectAsState()
    // Attack days counted within the chosen period, so the layer agrees with the markers shown.
    val periodScopedAttackTotals = remember(attackTotalsSnapshot, activePeriod) {
        attackTotalsSnapshot?.regions.orEmpty().mapNotNull { region ->
            val dates = region.dates
                .filter { activePeriod.contains(it.date) }
                .sortedByDescending { it.date }
            if (dates.isEmpty()) {
                null
            } else {
                region.copy(
                    attackCount = dates.size,
                    targetCount = dates.sumOf { it.targetCount },
                    dates = dates
                )
            }
        }
    }
    // Fuel and budget layers are a snapshot of one moment: shown for periods that include its year.
    fun showsSnapshot(asOf: String?): Boolean =
        asOf?.take(4)?.toIntOrNull()?.let(activePeriod::overlapsYear) ?: true
    val periodScopedFuelRestrictions = if (showsSnapshot(fuelRestrictionsSnapshot?.asOf)) fuelRestrictionsSnapshot?.regions.orEmpty() else emptyList()
    val periodScopedBudgetStress = if (showsSnapshot(regionalBudgetStressSnapshot?.asOf)) regionalBudgetStressSnapshot?.regions.orEmpty() else emptyList()
    val selectedAttackTotal = periodScopedAttackTotals.find {
        it.regionId == selectedAttackTotalRegionId
    }
    val selectedFuelRestriction = periodScopedFuelRestrictions.find { it.regionId == selectedFuelRegionId }
    val selectedBudgetStress = periodScopedBudgetStress.find { it.regionId == selectedBudgetRegionId }
    val context = LocalContext.current
    val activity = context as? Activity
    val uriHandler = LocalUriHandler.current
    fun recordFilterChangeForAds() {
        if (!adsDisabled) {
            activity?.let(AdMobManager::recordFilterChange)
        }
    }
    fun openEventDetails(event: EventEntity) {
        viewModel.selectEvent(event, selectedEventIcon)
        if (!adsDisabled) {
            activity?.let(AdMobManager::recordDetailView)
        }
        onNavigateToEventDetails()
    }

    LaunchedEffect(Unit) {
        val snapshots = withContext(Dispatchers.IO) {
            arrayOf(
                AssetDataLoader.loadRegionAttackTotals(context),
                AssetDataLoader.loadFuelRestrictions(context),
                AssetDataLoader.loadRegionalBudgetStress(context),
                AssetDataLoader.loadMapEventGroups(context)
            )
        }
        attackTotalsSnapshot = snapshots[0] as RegionAttackTotalsSnapshot?
        fuelRestrictionsSnapshot = snapshots[1] as FuelRestrictionsSnapshot?
        regionalBudgetStressSnapshot = snapshots[2] as RegionalBudgetStressSnapshot?
        mapEventGroupsSnapshot = snapshots[3] as MapEventGroupsSnapshot?
    }

    val mapMarkerGroups = remember(events, mapEventGroupsSnapshot) {
        buildMapMarkerGroups(events, mapEventGroupsSnapshot?.groups.orEmpty())
    }
    val selectedMapGroup = mapMarkerGroups.find { it.id == selectedMapGroupId }

    LaunchedEffect(mapMarkerGroups, selectedMapGroupId) {
        if (selectedMapGroupId != null && selectedMapGroup == null) {
            selectedMapGroupId = null
            viewModel.clearSelectedEvent()
        }
    }

    // Map zoom action state
    var zoomTrigger by remember { mutableStateOf(0) }
    var zoomAction by remember { mutableStateOf<String?>(null) }

    // Dialog state for filters & legend
    var showFilterSheet by remember { mutableStateOf(false) }
    var showLegendDialog by remember { mutableStateOf(false) }
    var clusterMarkers by remember(mapMarkerGroups) { mutableStateOf(emptyMap<String, String>()) }

    // Each type chip shows the marker icon that stands for the type on the map.
    val categories = listOf(
        Triple("All", if (isUk) "Усі" else "All", null),
        Triple("FUEL_SUPPLY_DISRUPTION", if (isUk) "Нафта" else "Oil", "loss_fuel_infrastructure_damaged_v3.png"),
        Triple("MILITARY_ASSET_DISRUPTION", if (isUk) "Військові цілі" else "Military targets", "legend/general-defense.webp"),
        Triple("SHADOW_FLEET_DISRUPTION", if (isUk) "Тіньовий флот" else "Shadow fleet", "map_marker_tanker.png"),
        Triple("MARITIME_ASSET_DISRUPTION", if (isUk) "Морський флот" else "Naval fleet", "map_marker_warship_v2.png"),
        Triple("INDUSTRIAL_DISRUPTION", if (isUk) "Промисловість" else "Industrial", "map_marker_factory.png"),
        Triple("INFRASTRUCTURE_DISRUPTION", if (isUk) "Інфраструктура" else "Infrastructure", "legend/electricity.webp")
    )
    val today = remember { Day.today() }
    val periodSections = remember(today, isUk) {
        listOf(
            null to listOf(PeriodFilter.ALL),
            (if (isUk) "Останні" else "Recent") to
                PeriodFilter.QUICK_COUNTS.map { PeriodFilter.lastWeeks(it, today) } +
                PeriodFilter.QUICK_COUNTS.map { PeriodFilter.lastMonths(it, today) },
            (if (isUk) "Тижні: ${monthName(today.month, true).lowercase()}" else "Weeks of ${monthName(today.month, false)}") to
                PeriodFilter.weeksOfMonth(today),
            (if (isUk) "Місяці ${today.year}" else "Months of ${today.year}") to PeriodFilter.monthsOfYear(today),
            (if (isUk) "Роки" else "Years") to PeriodFilter.years(today, FIRST_DATA_YEAR)
        )
    }

    val activeCategory by viewModel.selectedCategory.collectAsState()

    val selectedRegion by viewModel.selectedRegion.collectAsState()
    val selectedMaritimeArea by viewModel.selectedMaritimeArea.collectAsState()
    val isDarkTheme = MaterialTheme.colorScheme.background.luminance() < 0.5f
    fun selectMapGroup(group: MapMarkerGroup, markerImage: String) {
        viewModel.clearSelectedRegion()
        viewModel.clearSelectedMaritimeArea()
        selectedAttackTotalRegionId = null
        selectedFuelRegionId = null
        selectedBudgetRegionId = null
        selectedMapGroupId = group.id
        viewModel.selectEvent(group.representative, markerImage)
    }

    Box(
        modifier = Modifier
            .fillMaxSize()
            .background(MaterialTheme.colorScheme.background) // Custom premium dark canvas background
    ) {
        // Leaflet.js and OpenStreetMap real map view
        LeafletMapView(
            eventGroups = mapMarkerGroups,
            regions = regions,
            maritimeAreas = maritimeAreas,
            regionAttackTotals = periodScopedAttackTotals,
            fuelRestrictions = periodScopedFuelRestrictions,
            regionalBudgetStress = periodScopedBudgetStress,
            showAttackTotals = showAttackTotals,
            regionalLayer = regionalLayer.name,
            selectedEventGroupId = selectedMapGroupId,
            selectedRegionId = selectedRegion?.regionId,
            selectedMaritimeId = selectedMaritimeArea?.maritimeAreaId,
            isUk = isUk,
            isDarkTheme = isDarkTheme,
            onEventClick = { groupId, markerImage ->
                mapMarkerGroups.find { it.id == groupId }?.let { selectMapGroup(it, markerImage) }
            },
            onEventClusterClick = { clusterMarkers = it },
            onRegionClick = { regionId ->
                val rg = regions.find { it.regionId == regionId }
                if (rg != null) {
                    selectedMapGroupId = null
                    viewModel.clearSelectedEvent()
                    viewModel.clearSelectedMaritimeArea()
                    selectedAttackTotalRegionId = null
                    selectedFuelRegionId = null
                    selectedBudgetRegionId = null
                    viewModel.selectRegion(rg)
                }
            },
            onMaritimeAreaClick = { areaId ->
                val ar = maritimeAreas.find { it.maritimeAreaId == areaId }
                if (ar != null) {
                    selectedMapGroupId = null
                    viewModel.clearSelectedEvent()
                    viewModel.clearSelectedRegion()
                    selectedAttackTotalRegionId = null
                    selectedFuelRegionId = null
                    selectedBudgetRegionId = null
                    viewModel.selectMaritimeArea(ar)
                }
            },
            onAggregateRegionClick = { regionId ->
                when (regionalLayer) {
                    RegionalLayer.FUEL_RESTRICTIONS -> {
                        selectedFuelRegionId = if (selectedFuelRegionId == regionId) null else regionId
                        selectedBudgetRegionId = null
                        selectedAttackTotalRegionId = null
                    }
                    RegionalLayer.BUDGET_STRESS -> {
                        selectedBudgetRegionId = if (selectedBudgetRegionId == regionId) null else regionId
                        selectedFuelRegionId = null
                        selectedAttackTotalRegionId = null
                    }
                    RegionalLayer.NONE -> {
                        selectedAttackTotalRegionId = if (selectedAttackTotalRegionId == regionId) null else regionId
                        selectedFuelRegionId = null
                        selectedBudgetRegionId = null
                    }
                }
                selectedMapGroupId = null
                viewModel.clearSelectedEvent()
                viewModel.clearSelectedRegion()
                viewModel.clearSelectedMaritimeArea()
            },
            onMapClick = {
                selectedMapGroupId = null
                viewModel.clearSelectedEvent()
                viewModel.clearSelectedRegion()
                viewModel.clearSelectedMaritimeArea()
                selectedAttackTotalRegionId = null
                selectedFuelRegionId = null
                selectedBudgetRegionId = null
            },
            zoomTrigger = zoomTrigger,
            zoomAction = zoomAction,
            onZoomActionConsumed = { zoomAction = null },
            modifier = Modifier.fillMaxSize()
        )

        // Top filter chips (page 9)
        Column(
            modifier = Modifier
                .fillMaxWidth()
                .padding(horizontal = 16.dp)
                .statusBarsPadding()
                .padding(top = 2.dp)
        ) {
            var periodMenuExpanded by remember { mutableStateOf(false) }

            Column(
                modifier = Modifier
                    .fillMaxWidth()
                    .padding(bottom = 8.dp),
                horizontalAlignment = Alignment.CenterHorizontally
            ) {
                Text(
                    text = "BLACK SWAN",
                    color = if (isDarkTheme) Color.White else Color(0xFF020617),
                    fontSize = 24.sp,
                    lineHeight = 26.sp,
                    fontWeight = FontWeight.Black,
                    textAlign = TextAlign.Center
                )
                Text(
                    text = "WAR IMPACT MAP",
                    color = Color(0xFFEF4444),
                    fontSize = 13.sp,
                    lineHeight = 15.sp,
                    fontWeight = FontWeight.ExtraBold,
                    textAlign = TextAlign.Center
                )
            }

            // Marker name search (between title and filter chips)
            OutlinedTextField(
                value = searchQuery,
                onValueChange = { viewModel.searchQuery.value = it },
                singleLine = true,
                textStyle = LocalTextStyle.current.copy(fontSize = 14.sp),
                placeholder = {
                    Text(
                        text = if (isUk) "Пошук за назвою" else "Search by name",
                        fontSize = 14.sp
                    )
                },
                leadingIcon = {
                    Icon(
                        imageVector = Icons.Default.Search,
                        contentDescription = null,
                        modifier = Modifier.size(20.dp)
                    )
                },
                trailingIcon = {
                    if (searchQuery.isNotEmpty()) {
                        IconButton(onClick = { viewModel.searchQuery.value = "" }) {
                            Icon(
                                imageVector = Icons.Default.Close,
                                contentDescription = if (isUk) "Очистити" else "Clear",
                                modifier = Modifier.size(20.dp)
                            )
                        }
                    }
                },
                shape = RoundedCornerShape(20.dp),
                colors = OutlinedTextFieldDefaults.colors(
                    focusedContainerColor = MaterialTheme.colorScheme.surface,
                    unfocusedContainerColor = MaterialTheme.colorScheme.surface,
                    focusedBorderColor = MaterialTheme.colorScheme.primary,
                    unfocusedBorderColor = MaterialTheme.colorScheme.outlineVariant
                ),
                modifier = Modifier
                    .fillMaxWidth()
                    .padding(bottom = 8.dp)
            )

            // Category Chips List (page 9)
            LazyRow(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.spacedBy(8.dp)
            ) {
                item {
                    Box(
                        modifier = Modifier
                            .background(MaterialTheme.colorScheme.surface, RoundedCornerShape(20.dp))
                            .border(1.dp, MaterialTheme.colorScheme.outlineVariant, RoundedCornerShape(20.dp))
                            .clickable { periodMenuExpanded = true }
                            .padding(horizontal = 14.dp, vertical = 6.dp)
                    ) {
                        Row(verticalAlignment = Alignment.CenterVertically) {
                            Icon(
                                imageVector = Icons.Default.DateRange,
                                contentDescription = if (isUk) "Період" else "Period",
                                tint = MaterialTheme.colorScheme.onSurfaceVariant,
                                modifier = Modifier.size(16.dp)
                            )
                            Spacer(modifier = Modifier.width(6.dp))
                            Text(
                                text = activePeriod.label(isUk),
                                color = MaterialTheme.colorScheme.onSurface,
                                fontSize = 12.sp,
                                fontWeight = FontWeight.SemiBold
                            )
                            Spacer(modifier = Modifier.width(6.dp))
                            Icon(
                                imageVector = Icons.Default.KeyboardArrowDown,
                                contentDescription = null,
                                tint = MaterialTheme.colorScheme.onSurfaceVariant,
                                modifier = Modifier.size(16.dp)
                            )
                        }
                        DropdownMenu(
                            expanded = periodMenuExpanded,
                            onDismissRequest = { periodMenuExpanded = false },
                            modifier = Modifier.heightIn(max = 460.dp)
                        ) {
                            periodSections.forEach { (title, periods) ->
                                if (periods.isEmpty()) return@forEach
                                if (title != null) {
                                    HorizontalDivider()
                                    Text(
                                        text = title,
                                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                                        fontSize = 11.sp,
                                        fontWeight = FontWeight.SemiBold,
                                        modifier = Modifier.padding(start = 16.dp, top = 8.dp, bottom = 2.dp)
                                    )
                                }
                                periods.forEach { period ->
                                    val isActive = period == activePeriod
                                    DropdownMenuItem(
                                        text = {
                                            Text(
                                                text = period.label(isUk),
                                                fontWeight = if (isActive) FontWeight.Bold else FontWeight.Normal,
                                                color = if (isActive) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.onSurface
                                            )
                                        },
                                        onClick = {
                                            val previousPeriod = activePeriod
                                            viewModel.selectedPeriod.value = period
                                            selectedAttackTotalRegionId = null
                                            selectedFuelRegionId = null
                                            selectedBudgetRegionId = null
                                            selectedMapGroupId = null
                                            viewModel.clearSelectedEvent()
                                            val snapshotYear = when (regionalLayer) {
                                                RegionalLayer.FUEL_RESTRICTIONS -> fuelRestrictionsSnapshot?.asOf
                                                RegionalLayer.BUDGET_STRESS -> regionalBudgetStressSnapshot?.asOf
                                                RegionalLayer.NONE -> null
                                            }?.take(4)?.toIntOrNull()
                                            if (snapshotYear != null && !period.overlapsYear(snapshotYear)) {
                                                regionalLayer = RegionalLayer.NONE
                                            }
                                            periodMenuExpanded = false
                                            if (previousPeriod != period) {
                                                recordFilterChangeForAds()
                                            }
                                        }
                                    )
                                }
                            }
                        }
                    }
                }
                item {
                    val isSelected = showAttackTotals
                    Box(
                        modifier = Modifier
                            .background(if (isSelected) Color(0xFFF59E0B) else MaterialTheme.colorScheme.surface, RoundedCornerShape(20.dp))
                            .border(1.dp, Color(0xFFF59E0B), RoundedCornerShape(20.dp))
                            .clickable {
                                showAttackTotals = !showAttackTotals
                                regionalLayer = RegionalLayer.NONE
                                selectedAttackTotalRegionId = null
                                selectedFuelRegionId = null
                                selectedBudgetRegionId = null
                                selectedMapGroupId = null
                                viewModel.clearSelectedEvent()
                                recordFilterChangeForAds()
                            }
                            .padding(horizontal = 14.dp, vertical = 6.dp)
                    ) {
                        Text(
                            text = if (isUk) "\u0421\u0443\u043c\u0430\u0440\u043d\u0456 \u0430\u0442\u0430\u043a\u0438" else "Attack totals",
                            color = if (isSelected) MaterialTheme.colorScheme.surfaceVariant else MaterialTheme.colorScheme.onSurface,
                            fontSize = 12.sp,
                            fontWeight = FontWeight.SemiBold
                        )
                    }
                }
                item {
                    val isSelected = regionalLayer == RegionalLayer.FUEL_RESTRICTIONS
                    Box(
                        modifier = Modifier
                            .background(if (isSelected) Color(0xFFF97316) else MaterialTheme.colorScheme.surface, RoundedCornerShape(20.dp))
                            .border(1.dp, Color(0xFFF97316), RoundedCornerShape(20.dp))
                            .clickable {
                                regionalLayer = if (isSelected) RegionalLayer.NONE else RegionalLayer.FUEL_RESTRICTIONS
                                showAttackTotals = false
                                selectedAttackTotalRegionId = null
                                selectedFuelRegionId = null
                                selectedBudgetRegionId = null
                                selectedMapGroupId = null
                                viewModel.clearSelectedEvent()
                                recordFilterChangeForAds()
                            }
                            .padding(horizontal = 14.dp, vertical = 6.dp)
                    ) {
                        Text(
                            text = if (isUk) "\u041f\u0430\u043b\u0438\u0432\u043d\u0456 \u043e\u0431\u043c\u0435\u0436\u0435\u043d\u043d\u044f" else "Fuel restrictions",
                            color = if (isSelected) MaterialTheme.colorScheme.surfaceVariant else MaterialTheme.colorScheme.onSurface,
                            fontSize = 12.sp,
                            fontWeight = FontWeight.SemiBold
                        )
                    }
                }
                item {
                    val isSelected = regionalLayer == RegionalLayer.BUDGET_STRESS
                    Box(
                        modifier = Modifier
                            .background(if (isSelected) Color(0xFFDC2626) else MaterialTheme.colorScheme.surface, RoundedCornerShape(20.dp))
                            .border(1.dp, Color(0xFFDC2626), RoundedCornerShape(20.dp))
                            .clickable {
                                regionalLayer = if (isSelected) RegionalLayer.NONE else RegionalLayer.BUDGET_STRESS
                                showAttackTotals = false
                                selectedAttackTotalRegionId = null
                                selectedFuelRegionId = null
                                selectedBudgetRegionId = null
                                selectedMapGroupId = null
                                viewModel.clearSelectedEvent()
                                recordFilterChangeForAds()
                            }
                            .padding(horizontal = 14.dp, vertical = 6.dp)
                    ) {
                        Text(
                            text = if (isUk) "\u0414\u0435\u0444\u0456\u0446\u0438\u0442 \u0431\u044e\u0434\u0436\u0435\u0442\u0443" else "Budget deficit",
                            color = if (isSelected) MaterialTheme.colorScheme.surfaceVariant else MaterialTheme.colorScheme.onSurface,
                            fontSize = 12.sp,
                            fontWeight = FontWeight.SemiBold
                        )
                    }
                }
                items(categories) { (id, label, icon) ->
                    val isSelected = !showAttackTotals && regionalLayer == RegionalLayer.NONE && ((id == "All" && activeCategory == null) || (activeCategory == id))
                    Box(
                        modifier = Modifier
                            .background(if (isSelected) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.surface, RoundedCornerShape(20.dp))
                            .border(1.dp, MaterialTheme.colorScheme.outlineVariant, RoundedCornerShape(20.dp))
                            .clickable {
                                val previousCategory = activeCategory
                                val previousShowAttackTotals = showAttackTotals
                                val previousRegionalLayer = regionalLayer
                                val nextCategory = if (id == "All") null else id
                                showAttackTotals = false
                                regionalLayer = RegionalLayer.NONE
                                selectedAttackTotalRegionId = null
                                selectedFuelRegionId = null
                                selectedBudgetRegionId = null
                                if (id == "All") {
                                    viewModel.selectedCategory.value = null
                                } else {
                                    viewModel.selectedCategory.value = id
                                }
                                if (
                                    previousCategory != nextCategory ||
                                    previousShowAttackTotals ||
                                    previousRegionalLayer != RegionalLayer.NONE
                                ) {
                                    recordFilterChangeForAds()
                                }
                            }
                            .padding(start = if (icon != null) 6.dp else 14.dp, end = 14.dp, top = 6.dp, bottom = 6.dp)
                    ) {
                        Row(verticalAlignment = Alignment.CenterVertically) {
                            if (icon != null) {
                                AsyncImage(
                                    model = "file:///android_asset/$icon",
                                    contentDescription = null,
                                    modifier = Modifier.size(22.dp)
                                )
                                Spacer(modifier = Modifier.width(5.dp))
                            }
                            Text(
                                text = label,
                                color = if (isSelected) MaterialTheme.colorScheme.onPrimary else MaterialTheme.colorScheme.onSurface,
                                fontSize = 12.sp,
                                fontWeight = FontWeight.SemiBold
                            )
                        }
                    }
                }
            }
        }

        if (
            selectedMapGroup != null ||
            selectedAttackTotal != null ||
            selectedFuelRestriction != null ||
            selectedBudgetStress != null
        ) {
            Box(
                modifier = Modifier
                    .fillMaxSize()
                    .clickable(
                        indication = null,
                        interactionSource = remember { androidx.compose.foundation.interaction.MutableInteractionSource() }
                    ) {
                        selectedMapGroupId = null
                        viewModel.clearSelectedEvent()
                        selectedAttackTotalRegionId = null
                        selectedFuelRegionId = null
                        selectedBudgetRegionId = null
                    }
            )
        }

        // Map Control Floating Buttons (Zoom In, Zoom Out, Legend, Reset)
        Column(
            modifier = Modifier
                .align(Alignment.CenterEnd)
                .padding(end = 16.dp)
        ) {
            FloatingActionButton(
                onClick = {
                    zoomAction = "IN"
                    zoomTrigger++
                },
                containerColor = MaterialTheme.colorScheme.surface,
                contentColor = MaterialTheme.colorScheme.onSurface,
                modifier = Modifier.size(45.dp)
            ) {
                Icon(imageVector = Icons.Default.Add, contentDescription = "Zoom In")
            }

            Spacer(modifier = Modifier.height(8.dp))

            FloatingActionButton(
                onClick = {
                    zoomAction = "OUT"
                    zoomTrigger++
                },
                containerColor = MaterialTheme.colorScheme.surface,
                contentColor = MaterialTheme.colorScheme.onSurface,
                modifier = Modifier.size(45.dp)
            ) {
                Icon(imageVector = Icons.Default.Remove, contentDescription = "Zoom Out")
            }

            Spacer(modifier = Modifier.height(8.dp))

            FloatingActionButton(
                onClick = {
                    viewModel.clearSelectedEvent()
                    selectedAttackTotalRegionId = null
                    selectedFuelRegionId = null
                    selectedBudgetRegionId = null
                    zoomAction = "RESET"
                    zoomTrigger++
                },
                containerColor = MaterialTheme.colorScheme.surface,
                contentColor = MaterialTheme.colorScheme.onSurface,
                modifier = Modifier.size(45.dp)
            ) {
                Icon(imageVector = Icons.Default.Refresh, contentDescription = "Reset View")
            }

            Spacer(modifier = Modifier.height(8.dp))

            FloatingActionButton(
                onClick = { showLegendDialog = true },
                containerColor = MaterialTheme.colorScheme.surface,
                contentColor = MaterialTheme.colorScheme.onSurface,
                modifier = Modifier.size(45.dp)
            ) {
                Icon(imageVector = Icons.Default.Info, contentDescription = if (isUk) "Легенда карти" else "Map legend")
            }
        }

        selectedAttackTotal?.let { aggregate ->
            DismissibleBottomPanel(
                dismissKey = aggregate.regionId,
                modifier = Modifier
                    .align(Alignment.BottomCenter)
                    .fillMaxWidth()
                    .padding(horizontal = 16.dp)
                    .offset(y = if (adsDisabled || !adsReady) (-16).dp else (-104).dp),
                onDismiss = {
                    selectedAttackTotalRegionId = null
                }
            ) {
                Card(
                    colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surface),
                    modifier = Modifier
                        .fillMaxWidth()
                        .border(1.dp, Color(0xFFF59E0B), RoundedCornerShape(12.dp)),
                    shape = RoundedCornerShape(12.dp)
                ) {
                    Column(
                        modifier = Modifier
                            .padding(16.dp)
                            .heightIn(max = 360.dp)
                            .verticalScroll(rememberScrollState())
                    ) {
                        Row(verticalAlignment = Alignment.CenterVertically) {
                            Column(modifier = Modifier.weight(1f)) {
                                Text(
                                    text = if (isUk) aggregate.regionNameUk else aggregate.regionNameEn,
                                    color = MaterialTheme.colorScheme.onSurface,
                                    fontSize = 16.sp,
                                    fontWeight = FontWeight.Bold
                                )
                                Text(
                                    text = if (isUk) "\u0430\u0442\u0430\u043a \u0437\u0430 \u0443\u043d\u0456\u043a\u0430\u043b\u044c\u043d\u0438\u043c\u0438 \u0434\u0430\u0442\u0430\u043c\u0438" else "attack days",
                                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                                    fontSize = 11.sp
                                )
                            }
                            Text(
                                text = aggregate.attackCount.toString(),
                                color = Color(0xFFFBBF24),
                                fontSize = 28.sp,
                                fontWeight = FontWeight.Bold
                            )
                        }
                        Spacer(modifier = Modifier.height(6.dp))
                        Text(
                            text = if (isUk) "\u0426\u0456\u043b\u0435\u0439: ${aggregate.targetCount}" else "Targets: ${aggregate.targetCount}",
                            color = MaterialTheme.colorScheme.onSurfaceVariant,
                            fontSize = 11.sp
                        )
                        Text(
                            text = if (isUk) attackTotalsSnapshot?.metricDescriptionUk.orEmpty() else attackTotalsSnapshot?.metricDescriptionEn.orEmpty(),
                            color = MaterialTheme.colorScheme.onSurfaceVariant,
                            fontSize = 11.sp,
                            modifier = Modifier.padding(top = 8.dp)
                        )
                        Spacer(modifier = Modifier.height(10.dp))
                        aggregate.dates.forEach { day ->
                            Column(modifier = Modifier.padding(vertical = 4.dp)) {
                                Text(
                                    text = "${day.date}  (${day.targetCount})",
                                    color = MaterialTheme.colorScheme.onSurface,
                                    fontSize = 12.sp,
                                    fontWeight = FontWeight.SemiBold
                                )
                                Text(
                                    text = (if (isUk || day.objectsEn.isEmpty()) day.objects else day.objectsEn).joinToString(", "),
                                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                                    fontSize = 11.sp
                                )
                            }
                        }
                    }
                }
            }
        }

        selectedFuelRestriction?.let { region ->
            DismissibleBottomPanel(
                dismissKey = region.regionId,
                modifier = Modifier
                    .align(Alignment.BottomCenter)
                    .fillMaxWidth()
                    .padding(horizontal = 16.dp)
                    .offset(y = if (adsDisabled || !adsReady) (-16).dp else (-104).dp),
                onDismiss = {
                    selectedFuelRegionId = null
                }
            ) {
                RegionalIndicatorCard(
                    title = if (isUk) region.regionNameUk else region.regionNameEn,
                    metric = region.severity.toString(),
                    metricLabel = if (isUk) "\u0406\u043d\u0434\u0435\u043a\u0441 \u0433\u043e\u0441\u0442\u0440\u043e\u0442\u0438 (0-4)" else "Severity index (0-4)",
                    accent = Color(0xFFF97316),
                    adsDisabled = adsDisabled,
                    adsReady = adsReady,
                    sourceUrl = region.sourceUrl,
                    sourceLabel = if (isUk) "\u0414\u0436\u0435\u0440\u0435\u043b\u043e" else "Source",
                    uriHandler = uriHandler
                ) {
                    val fuelAsOf = fuelRestrictionsSnapshot?.asOf.orEmpty()
                    IndicatorRow(if (isUk) "Станом на" else "As of", fuelAsOf.ifBlank { "-" })
                    IndicatorRow(if (isUk) "\u0421\u0442\u0430\u0442\u0443\u0441" else "Status", if (isUk) region.statusUk else region.statusEn)
                    IndicatorRow(if (isUk) "\u0411\u0435\u043d\u0437\u0438\u043d, \u043b" else "Gasoline, L", region.gasolineLimitLiters?.toInt()?.toString() ?: "-")
                    IndicatorRow(if (isUk) "\u0414\u0438\u0437\u0435\u043b\u044c, \u043b" else "Diesel, L", region.dieselLimitLiters?.toInt()?.toString() ?: "-")
                    Text(
                        text = if (isUk) region.coverageUk else region.coverageEn,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                        fontSize = 11.sp,
                        modifier = Modifier.padding(top = 8.dp)
                    )
                    Text(
                        text = if (isUk) region.restrictionUk else region.restrictionEn,
                        color = MaterialTheme.colorScheme.onSurface,
                        fontSize = 12.sp,
                        modifier = Modifier.padding(top = 8.dp)
                    )
                    // Entries dated before the snapshot; one equal to the current state shows since when it holds.
                    RegionHistorySection(
                        isUk = isUk,
                        lines = region.history
                            .filter { it.asOf < fuelAsOf }
                            .sortedByDescending { it.asOf }
                            .map { state ->
                                RegionHistoryLine(
                                    date = state.asOf,
                                    headline = fuelHistoryHeadline(state, isUk),
                                    details = localizedText(isUk, state.restrictionUk, state.restrictionEn),
                                    sourceUrl = state.sourceUrl
                                )
                            },
                        uriHandler = uriHandler
                    )
                }
            }
        }

        selectedBudgetStress?.let { region ->
            DismissibleBottomPanel(
                dismissKey = region.regionId,
                modifier = Modifier
                    .align(Alignment.BottomCenter)
                    .fillMaxWidth()
                    .padding(horizontal = 16.dp)
                    .offset(y = if (adsDisabled || !adsReady) (-16).dp else (-104).dp),
                onDismiss = {
                    selectedBudgetRegionId = null
                }
            ) {
                RegionalIndicatorCard(
                    title = if (isUk) region.regionNameUk else region.regionNameEn,
                    metric = "${formatIndicatorNumber(region.deficitPercentRevenue)}%",
                    metricLabel = if (isUk) "\u0414\u0435\u0444\u0456\u0446\u0438\u0442 \u0432\u0456\u0434 \u0432\u043b\u0430\u0441\u043d\u0438\u0445 \u0434\u043e\u0445\u043e\u0434\u0456\u0432" else "Deficit of own revenue",
                    accent = Color(0xFFDC2626),
                    adsDisabled = adsDisabled,
                    adsReady = adsReady,
                    sourceUrl = region.budgetSourceUrl,
                    sourceLabel = if (isUk) "\u0414\u0436\u0435\u0440\u0435\u043b\u043e \u0431\u044e\u0434\u0436\u0435\u0442\u0443" else "Budget source",
                    uriHandler = uriHandler
                ) {
                    val budgetAsOf = regionalBudgetStressSnapshot?.asOf.orEmpty()
                    IndicatorRow(if (isUk) "Станом на" else "As of", budgetAsOf.ifBlank { "-" })
                    IndicatorRow(if (isUk) "\u0411\u0430\u043b\u0430\u043d\u0441" else "Balance", if (isUk) region.statusUk else region.statusEn)
                    IndicatorRow(if (isUk) "\u0414\u0435\u0444\u0456\u0446\u0438\u0442, \u043c\u043b\u043d \u0440\u0443\u0431." else "Deficit, RUB m", region.deficitMillionRub?.let(::formatIndicatorNumber) ?: "-")
                    IndicatorRow(if (isUk) "\u0412\u043b\u0430\u0441\u043d\u0456 \u0434\u043e\u0445\u043e\u0434\u0438, \u043c\u043b\u0440\u0434 \u0440\u0443\u0431." else "Own revenue, RUB bn", region.ownRevenueBillionRub?.let(::formatIndicatorNumber) ?: "-")
                    val figuresAsOf = regionalBudgetStressSnapshot?.figuresAsOf ?: budgetAsOf
                    IndicatorRow(if (isUk) "Держборг на $figuresAsOf, млрд руб." else "Public debt on $figuresAsOf, RUB bn", region.publicDebtJuneBillionRub?.let(::formatIndicatorNumber) ?: "-")
                    IndicatorRow(if (isUk) "\u0417\u043c\u0456\u043d\u0430 \u0431\u043e\u0440\u0433\u0443 \u0437 \u0441\u0456\u0447\u043d\u044f" else "Debt change since January", region.debtChangePercent?.let { "${formatIndicatorNumber(it)}%" } ?: "-")
                    Text(
                        text = if (isUk) region.descriptionUk else region.descriptionEn,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                        fontSize = 11.sp,
                        modifier = Modifier.padding(top = 8.dp)
                    )
                    Text(
                        text = if (isUk) "\u0414\u0436\u0435\u0440\u0435\u043b\u043e \u0431\u043e\u0440\u0433\u0443" else "Debt source",
                        color = Color(0xFF60A5FA),
                        fontSize = 11.sp,
                        modifier = Modifier.clickable { uriHandler.openUri(region.debtSourceUrl) }.padding(top = 10.dp)
                    )
                    RegionHistorySection(
                        isUk = isUk,
                        lines = region.history
                            .filter { it.asOf < budgetAsOf }
                            .sortedByDescending { it.asOf }
                            .map { state ->
                                RegionHistoryLine(
                                    date = state.asOf,
                                    headline = listOfNotNull(
                                        localizedText(isUk, state.statusUk, state.statusEn).takeIf { it.isNotBlank() },
                                        state.deficitPercentRevenue?.let { "${formatIndicatorNumber(it)}%" }
                                    ).joinToString(" · "),
                                    details = localizedText(isUk, state.descriptionUk, state.descriptionEn),
                                    sourceUrl = state.budgetSourceUrl
                                )
                            },
                        uriHandler = uriHandler
                    )
                }
            }
        }

        // Selected Event Preview Bottom Panel (page 9).
        // Shown only after tapping an event; swipe left/right (or tap the map) to dismiss.
        selectedMapGroup?.let { group ->
            val event = group.representative
            val sortedOccurrences = remember(group.id, group.occurrences) {
                group.occurrences.sortedByDescending(EventEntity::date)
            }
            var showRecords by remember(group.id) { mutableStateOf(false) }
            val listedRows = if (showRecords) group.records.sortedByDescending(EventEntity::date) else sortedOccurrences
            val sourceCount = group.records
                .flatMap { it.sources.split(",") }
                .map(String::trim)
                .filter(String::isNotEmpty)
                .toSet()
                .size
            DismissibleBottomPanel(
                dismissKey = group.id,
                modifier = Modifier
                    .align(Alignment.BottomCenter)
                    .fillMaxWidth()
                    .padding(horizontal = 16.dp)
                    .offset(y = if (adsDisabled || !adsReady) (-16).dp else (-104).dp),
                onDismiss = {
                    selectedMapGroupId = null
                    viewModel.clearSelectedEvent()
                }
            ) {
                Card(
                    colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surface),
                    modifier = Modifier
                        .fillMaxWidth()
                        .border(1.dp, MaterialTheme.colorScheme.outlineVariant, RoundedCornerShape(12.dp))
                        .clickable(enabled = group.records.size == 1 && !group.isCountAggregate && group.azovVesselType == null) {
                            openEventDetails(event)
                        },
                    shape = RoundedCornerShape(12.dp)
                ) {
                    Column(modifier = Modifier.padding(16.dp)) {
                        Row(verticalAlignment = Alignment.CenterVertically) {
                            AsyncImage(
                                model = "file:///android_asset/${selectedEventIcon ?: "fire_marker.png"}",
                                contentDescription = null,
                                modifier = Modifier.size(if (selectedEventIcon == null || selectedEventIcon == "fire_marker.png") 32.dp else 56.dp)
                            )
                            Spacer(modifier = Modifier.width(8.dp))
                            Text(
                                text = categoryLabel(event.category, isUk),
                                fontSize = 11.sp,
                                color = MaterialTheme.colorScheme.onSurfaceVariant,
                                fontWeight = FontWeight.Bold,
                                fontFamily = FontFamily.Monospace,
                                maxLines = 2,
                                overflow = TextOverflow.Ellipsis,
                                modifier = Modifier.weight(1f)
                            )
                            Spacer(modifier = Modifier.width(8.dp))
                            Text(
                                text = if (group.azovVesselType != null || group.countsRecords) {
                                    if (isUk) "Записів · ${group.hitCount}" else "Records · ${group.hitCount}"
                                } else if (group.isCountAggregate || group.hitCount == 1) {
                                    event.date
                                } else if (isUk) {
                                    "Дат у записах · ${group.hitCount}"
                                } else {
                                    "Recorded dates · ${group.hitCount}"
                                },
                                fontSize = 11.sp,
                                color = MaterialTheme.colorScheme.onSurfaceVariant,
                                softWrap = false
                            )
                        }

                        Spacer(modifier = Modifier.height(8.dp))

                        Text(
                            text = localizedText(isUk, event.titleUk, event.titleEn),
                            fontSize = 15.sp,
                            fontWeight = FontWeight.Bold,
                            color = MaterialTheme.colorScheme.onSurface,
                            lineHeight = 20.sp
                        )

                        Spacer(modifier = Modifier.height(6.dp))

                        if (group.azovVesselType != null) {
                            Text(
                                if (isUk) "Лічильник показує записи. Одне судно може згадуватися в кількох записах."
                                else "The count shows records. A vessel may appear in multiple records.",
                                fontSize = 12.sp
                            )
                        } else if (group.isCountAggregate) {
                            val count = group.reportedVesselCount
                            Text(
                                text = when {
                                    count == null && isUk -> "Кількість суден за добу не підтверджена"
                                    count == null -> "Daily vessel total unverified"
                                    isUk -> "Усього суден у добовому зведенні · $count"
                                    else -> "All vessels in the daily report · $count"
                                },
                                fontSize = 13.sp
                            )
                            if (count != null) {
                                Text(
                                    if (isUk) "Зведення може включати судна з окремими іменними картками."
                                    else "The report may include vessels with individual named entries.",
                                    fontSize = 12.sp
                                )
                            }
                            val note = if (isUk) group.reportNoteUk else group.reportNoteEn
                            if (note != null) Text(note, fontSize = 12.sp)
                            group.reportSourceUrl?.takeIf { it.startsWith("https://") }?.let { url ->
                                TextButton(onClick = { uriHandler.openUri(url) }) {
                                    Text(if (isUk) "Відкрити зведення" else "Open report")
                                }
                            }
                        } else {
                            Text(
                                text = localizedText(isUk, event.approximateLocationLabelUk, event.approximateLocationLabelEn),
                                fontSize = 12.sp,
                                color = Color(0xFF38BDF8)
                            )
                        }
                        if (group.records.size > 1 && !group.isCountAggregate) {
                            val basis = when (group.groupingBasis) {
                                "asset" -> if (isUk) "Спільний ідентифікатор об’єкта" else "Shared asset identifier"
                                "label" -> if (isUk) "Збіг назви, категорії й точки на карті" else "Matching label, category and map point"
                                "vessel" -> if (isUk) "Збіг назви, типу судна й акваторії" else "Matching vessel name, type and sea area"
                                "curated_object" -> if (isUk) "Один об’єкт за перевіреним групуванням" else "One object in the curated grouping"
                                "curated_type" -> if (isUk) "Об’єкти одного типу в цьому регіоні" else "Objects of one type in this region"
                                "curated_topic" -> if (isUk) "Повідомлення однієї теми в цьому регіоні" else "Reports on one topic in this region"
                                else -> null
                            }
                            if (basis != null) Text(basis, fontSize = 11.sp)
                        }
                        if (group.isCountAggregate || group.records.size > group.occurrences.size) {
                            TextButton(onClick = { showRecords = !showRecords }) {
                                Text(if (isUk) "Вихідні записи (${group.records.size})" else "Source records (${group.records.size})")
                            }
                        }
                        if (group.azovVesselType != null || showRecords || (group.occurrences.size > 1 && !group.isCountAggregate)) {
                            Text(
                                text = if (showRecords || group.azovVesselType != null || group.countsRecords) {
                                    if (isUk) "Записи бібліотеки" else "Library records"
                                } else if (isUk) "Історія за датами" else "History by date",
                                fontSize = 11.sp
                            )
                            Spacer(modifier = Modifier.height(4.dp))
                            Column(
                                modifier = Modifier
                                    .fillMaxWidth()
                                    .heightIn(max = 180.dp)
                                    .verticalScroll(rememberScrollState())
                            ) {
                                listedRows.forEachIndexed { index, occurrence ->
                                    Row(
                                        modifier = Modifier
                                            .fillMaxWidth()
                                            .clickable {
                                                openEventDetails(occurrence)
                                            }
                                            .padding(vertical = 8.dp),
                                        verticalAlignment = Alignment.CenterVertically
                                    ) {
                                        Text(
                                            text = occurrence.date,
                                            color = Color(0xFF38BDF8),
                                            fontSize = 11.sp,
                                            fontFamily = FontFamily.Monospace,
                                            modifier = Modifier.width(82.dp)
                                        )
                                        Text(
                                            text = localizedText(isUk, occurrence.titleUk, occurrence.titleEn),
                                            color = MaterialTheme.colorScheme.onSurface,
                                            fontSize = 12.sp,
                                            lineHeight = 16.sp,
                                            modifier = Modifier.weight(1f)
                                        )
                                        Icon(
                                            imageVector = Icons.Default.ChevronRight,
                                            contentDescription = null,
                                            tint = MaterialTheme.colorScheme.onSurfaceVariant,
                                            modifier = Modifier.size(16.dp)
                                        )
                                    }
                                    if (index < listedRows.lastIndex) {
                                        HorizontalDivider(color = MaterialTheme.colorScheme.surfaceVariant)
                                    }
                                }
                                group.azovDailyReports.forEach { report ->
                                    val url = report.reportSourceUrl?.takeIf { it.startsWith("https://") }
                                        ?: return@forEach
                                    val count = report.reportedVesselCount?.takeIf { report.allRecordsVisible }
                                    TextButton(onClick = { uriHandler.openUri(url) }) {
                                        val label = if (isUk) "Добове зведення" else "Daily report"
                                        Text(listOfNotNull(label, report.representative.date, count?.toString()).joinToString(" · "))
                                    }
                                }
                            }
                        }

                        Spacer(modifier = Modifier.height(10.dp))

                        Row(verticalAlignment = Alignment.CenterVertically) {
                            Icon(
                                imageVector = Icons.Default.Source,
                                contentDescription = "Sources",
                                tint = MaterialTheme.colorScheme.onSurfaceVariant,
                                modifier = Modifier.size(14.dp)
                            )
                            Spacer(modifier = Modifier.width(4.dp))
                            Text(
                                text = "$sourceCount ${if (isUk) "джерел" else "sources"}",
                                fontSize = 11.sp,
                                color = MaterialTheme.colorScheme.onSurfaceVariant
                            )
                            Spacer(modifier = Modifier.weight(1f))
                            Text(
                                text = if (group.records.size == 1 && !group.isCountAggregate) {
                                    if (isUk) "Детальніше" else "Details"
                                } else if (group.isCountAggregate) {
                                    if (isUk) "За добу" else "Daily report"
                                } else {
                                    if (isUk) "Усі дати" else "All dates"
                                },
                                fontSize = 12.sp,
                                color = MaterialTheme.colorScheme.onSurface,
                                fontWeight = FontWeight.Bold,
                                softWrap = false
                            )
                        }
                    }
                }
            }
        }

        if (SHOW_SCREENSHOT_ADS && !adsDisabled && adsReady) {
            Box(
                modifier = Modifier
                    .align(Alignment.BottomCenter)
                    .fillMaxWidth(),
                contentAlignment = Alignment.Center
            ) {
                AdMobBanner(modifier = Modifier.fillMaxWidth())
            }
        }
        // --- FILTER PANEL BOTTOM SHEET DIALOG (page 9) ---
        if (showFilterSheet) {
            Dialog(onDismissRequest = { showFilterSheet = false }) {
                Card(
                    colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surface),
                    shape = RoundedCornerShape(16.dp),
                    modifier = Modifier
                        .fillMaxWidth()
                        .padding(16.dp)
                        .border(1.dp, MaterialTheme.colorScheme.outlineVariant, RoundedCornerShape(16.dp))
                ) {
                    Column(
                        modifier = Modifier
                            .padding(20.dp)
                            .verticalScroll(rememberScrollState())
                    ) {
                        Row(verticalAlignment = Alignment.CenterVertically) {
                            Text(
                                text = if (isUk) "ДЕТАЛЬНІ ФІЛЬТРИ" else "DETAILED FILTERS",
                                fontSize = 16.sp,
                                fontWeight = FontWeight.Bold,
                                color = MaterialTheme.colorScheme.onSurface,
                                fontFamily = FontFamily.Monospace
                            )
                            Spacer(modifier = Modifier.weight(1f))
                            IconButton(onClick = { showFilterSheet = false }) {
                                Icon(imageVector = Icons.Default.Close, contentDescription = if (isUk) "Закрити легенду" else "Close legend", tint = MaterialTheme.colorScheme.onSurface)
                            }
                        }

                        Spacer(modifier = Modifier.height(16.dp))

                        // Theater Filter
                        Text(
                            text = if (isUk) "Театр дій" else "Theater of Action",
                            fontSize = 12.sp,
                            color = MaterialTheme.colorScheme.onSurfaceVariant
                        )
                        Spacer(modifier = Modifier.height(6.dp))
                        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                            val theaterList = listOf("RUSSIA_INTERNAL", "BLACK_SEA", "AZOV_SEA", "BALTIC_SEA")
                            theaterList.forEach { th ->
                                val active = viewModel.selectedTheater.collectAsState().value == th
                                Box(
                                    modifier = Modifier
                                        .background(if (active) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.surfaceVariant, RoundedCornerShape(20.dp))
                                        .border(1.dp, MaterialTheme.colorScheme.outlineVariant, RoundedCornerShape(20.dp))
                                        .clickable {
                                            viewModel.selectedTheater.value = if (active) null else th
                                            recordFilterChangeForAds()
                                        }
                                        .padding(horizontal = 14.dp, vertical = 6.dp)
                                ) {
                                    Text(
                                        text = th.replace("_", " "),
                                        color = if (active) MaterialTheme.colorScheme.onPrimary else MaterialTheme.colorScheme.onSurface,
                                        fontSize = 12.sp,
                                        fontWeight = FontWeight.SemiBold
                                    )
                                }
                            }
                        }

                        Spacer(modifier = Modifier.height(16.dp))

                        // Severity Filter
                        Text(
                            text = if (isUk) "Рівень серйозності" else "Severity Level",
                            fontSize = 12.sp,
                            color = MaterialTheme.colorScheme.onSurfaceVariant
                        )
                        Spacer(modifier = Modifier.height(6.dp))
                        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                            val severityList = listOf("LOW", "MEDIUM", "HIGH", "SYSTEMIC")
                            severityList.forEach { sev ->
                                val active = viewModel.selectedSeverity.collectAsState().value == sev
                                Box(
                                    modifier = Modifier
                                        .background(if (active) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.surfaceVariant, RoundedCornerShape(20.dp))
                                        .border(1.dp, MaterialTheme.colorScheme.outlineVariant, RoundedCornerShape(20.dp))
                                        .clickable {
                                            viewModel.selectedSeverity.value = if (active) null else sev
                                            recordFilterChangeForAds()
                                        }
                                        .padding(horizontal = 14.dp, vertical = 6.dp)
                                ) {
                                    Text(
                                        text = sev,
                                        color = if (active) MaterialTheme.colorScheme.onPrimary else MaterialTheme.colorScheme.onSurface,
                                        fontSize = 12.sp,
                                        fontWeight = FontWeight.SemiBold
                                    )
                                }
                            }
                        }

                        Spacer(modifier = Modifier.height(24.dp))

                        Row(
                            modifier = Modifier.fillMaxWidth(),
                            horizontalArrangement = Arrangement.spacedBy(12.dp)
                        ) {
                            OutlinedButton(
                                onClick = {
                                    viewModel.resetFilters()
                                    showFilterSheet = false
                                    recordFilterChangeForAds()
                                },
                                modifier = Modifier.weight(1f),
                                border = ButtonDefaults.outlinedButtonBorder.copy(
                                    brush = Brush.linearGradient(listOf(Color(0xFFEF4444), Color(0xFFEF4444)))
                                )
                            ) {
                                Text(text = if (isUk) "Скинути" else "Reset", color = Color(0xFFEF4444))
                            }

                            Button(
                                onClick = { showFilterSheet = false },
                                modifier = Modifier.weight(1f),
                                colors = ButtonDefaults.buttonColors(containerColor = MaterialTheme.colorScheme.primary, contentColor = MaterialTheme.colorScheme.onPrimary)
                            ) {
                                Text(text = if (isUk) "Застосувати" else "Apply")
                            }
                        }
                    }
                }
            }
        }

        if (clusterMarkers.isNotEmpty()) {
            MapClusterDialog(
                entries = mapMarkerGroups.mapNotNull { group ->
                    clusterMarkers[group.id]?.let { image -> group to image }
                },
                isUk = isUk,
                onDismiss = { clusterMarkers = emptyMap() },
                onChoose = { group, image ->
                    clusterMarkers = emptyMap()
                    selectMapGroup(group, image)
                }
            )
        }

        // --- LEGEND DIALOG ---
        if (showLegendDialog) {
            Dialog(onDismissRequest = { showLegendDialog = false }) {
                Card(
                    colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surface),
                    shape = RoundedCornerShape(16.dp),
                    modifier = Modifier
                        .fillMaxWidth()
                        .padding(16.dp)
                        .border(1.dp, MaterialTheme.colorScheme.outlineVariant, RoundedCornerShape(16.dp))
                ) {
                    Column(modifier = Modifier.padding(20.dp)) {
                        Row(verticalAlignment = Alignment.CenterVertically) {
                            Text(
                                text = if (isUk) "ЛЕГЕНДА КАРТИ" else "MAP LEGEND",
                                fontSize = 16.sp,
                                fontWeight = FontWeight.Bold,
                                color = MaterialTheme.colorScheme.onSurface,
                                fontFamily = FontFamily.Monospace
                            )
                            Spacer(modifier = Modifier.weight(1f))
                            IconButton(onClick = { showLegendDialog = false }) {
                                Icon(imageVector = Icons.Default.Close, contentDescription = "Close", tint = MaterialTheme.colorScheme.onSurface)
                            }
                        }

                        Column(Modifier.weight(1f, fill = false).verticalScroll(rememberScrollState())) {
                            LegendIconRow("wildberries_marker_logo_v1.png", "Wildberries")
                            LegendIconRow("map_marker_airfield.png", if (isUk) "Аеродром" else "Airfield")
                            LegendIconRow(SANCTIONS_MARKER_ASSET, if (isUk) "Санкції та перевірки" else "Sanctions and inspections")
                            LegendIconRow("map_marker_fuel_crisis.png", if (isUk) "Паливна криза" else "Fuel crisis")
                            LegendIconRow("map_marker_information.png", if (isUk) "Інформаційна подія" else "Information event")
                            LegendIconRow("fire_marker.png", if (isUk) "Інші події" else "Other events")
                            Spacer(Modifier.height(12.dp))

                            LegendRow(color = Color(0xFFEF4444), label = if (isUk) "Збій енергетичного експорту" else "Energy export disruption")
                            LegendRow(color = Color(0xFFF97316), label = if (isUk) "Ураження тіньового флоту" else "Shadow fleet disruption")
                            LegendRow(color = Color(0xFF10B981), label = if (isUk) "Логістичний чи портовий збій" else "Port or logistics disruption")
                            LegendRow(color = Color(0xFF38BDF8), label = if (isUk) "Морська регіональна зона" else "Maritime regional zone")
                            Spacer(Modifier.height(12.dp))
                            Text(
                                text = if (isUk) {
                                    "Усі маркери та зони відображають узагальнені й неточні координати з міркувань безпеки."
                                } else {
                                    "All boundaries and zones represent generalized and inaccurate locations for security purposes."
                                },
                                fontSize = 11.sp,
                                color = MaterialTheme.colorScheme.onSurfaceVariant,
                                lineHeight = 16.sp
                            )

                            Spacer(Modifier.height(16.dp))
                            Divider(color = MaterialTheme.colorScheme.outlineVariant)
                            Spacer(Modifier.height(12.dp))
                            Text(
                                text = if (isUk) "Типи маркерів" else "Marker types",
                                style = MaterialTheme.typography.titleSmall
                            )
                            LegendIconRow("loss_fuel_infrastructure_damaged_v3.png", if (isUk) "Нафтогазова інфраструктура" else "Oil and gas infrastructure")
                            LegendIconRow("map_marker_warship_v2.png", if (isUk) "Військовий корабель" else "Warship")
                            LegendIconRow("map_marker_civilian_vessel.png", if (isUk) "Цивільне судно / тіньовий флот" else "Civilian vessel / shadow fleet")
                            LegendIconRow("map_marker_tanker.png", if (isUk) "Нафтовий або газовий танкер" else "Oil or gas tanker")
                            LegendIconRow("map_marker_submarine.png", if (isUk) "Підводний човен" else "Submarine")
                            LegendIconRow("map_marker_moskva.png", if (isUk) "Крейсер «Москва»" else "Cruiser Moskva")
                            LegendIconRow("map_marker_bridge.png", if (isUk) "Міст" else "Bridge")
                            LegendIconRow("map_marker_crimean_bridge.png", if (isUk) "Кримський міст" else "Crimean Bridge")
                            LegendIconRow("legend/electricity.webp", if (isUk) "Енергетика" else "Electric power")
                            LegendIconRow("legend/railway.webp", if (isUk) "Залізниця" else "Railway")
                            LegendIconRow("legend/port.webp", if (isUk) "Порт" else "Port")
                            LegendIconRow("legend/logistics.webp", if (isUk) "Логістичний центр" else "Logistics centre")
                            LegendIconRow("legend/ozon.webp", "Ozon")
                            LegendIconRow("map_marker_military_depot.png", if (isUk) "Військові об’єкти та склади" else "Military sites and depots")
                            LegendIconRow("legend/droneport.webp", if (isUk) "Дронопорт" else "Droneport")
                            LegendIconRow("legend/radar.webp", if (isUk) "Радіолокаційна станція" else "Radar station")
                            LegendIconRow("legend/air-defense.webp", if (isUk) "Протиповітряна оборона" else "Air defense")
                            LegendIconRow("map_marker_factory.png", if (isUk) "Промислові підприємства" else "Industrial facilities")
                            LegendIconRow("map_marker_chemical_plant.png", if (isUk) "Хімічний завод" else "Chemical plant")
                            LegendIconRow("map_marker_distillery.png", if (isUk) "Спиртзавод" else "Distillery")
                        }
                    }
                }
            }
        }
    }
}

@Composable
private fun MapClusterDialog(
    entries: List<Pair<MapMarkerGroup, String>>,
    isUk: Boolean,
    onDismiss: () -> Unit,
    onChoose: (MapMarkerGroup, String) -> Unit
) {
    val categories = entries.groupBy { (group, _) -> categoryLabel(group.representative.category, isUk) }
    AlertDialog(
        onDismissRequest = onDismiss,
        title = { Text(if (isUk) "Маркери поруч · ${entries.size}" else "Nearby markers · ${entries.size}") },
        text = {
            LazyColumn(Modifier.fillMaxWidth().heightIn(max = 420.dp)) {
                categories.toSortedMap().forEach { (category, markers) ->
                    item(key = "category_$category") {
                        Text(
                            "$category · ${markers.size}",
                            modifier = Modifier.padding(vertical = 8.dp),
                            style = MaterialTheme.typography.titleSmall
                        )
                    }
                    items(markers.sortedByDescending { it.first.representative.date }, key = { it.first.id }) { (group, image) ->
                        val event = group.representative
                        ListItem(
                            modifier = Modifier.clickable { onChoose(group, image) },
                            headlineContent = { Text(localizedText(isUk, event.titleUk, event.titleEn)) },
                            supportingContent = {
                                Text(
                                    if (group.records.size == 1) event.date
                                    else if (isUk) "${event.date} · ${group.records.size} записів"
                                    else "${event.date} · ${group.records.size} records"
                                )
                            },
                            leadingContent = {
                                AsyncImage("file:///android_asset/$image", null, Modifier.size(32.dp))
                            }
                        )
                    }
                }
            }
        },
        confirmButton = {
            TextButton(onClick = onDismiss) { Text(if (isUk) "Закрити" else "Close") }
        }
    )
}

@Composable
private fun LegendIconRow(asset: String, label: String) {
    Row(
        modifier = Modifier.fillMaxWidth().padding(vertical = 4.dp),
        verticalAlignment = Alignment.CenterVertically
    ) {
        AsyncImage(
            model = "file:///android_asset/$asset",
            contentDescription = null,
            modifier = Modifier.size(36.dp)
        )
        Spacer(Modifier.width(12.dp))
        Text(label, style = MaterialTheme.typography.bodyMedium)
    }
}

@Composable
fun LegendRow(color: Color, label: String) {
    Row(
        modifier = Modifier
            .fillMaxWidth()
            .padding(vertical = 6.dp),
        verticalAlignment = Alignment.CenterVertically
    ) {
        Box(
            modifier = Modifier
                .size(14.dp)
                .background(color.copy(alpha = 0.3f), RoundedCornerShape(4.dp))
                .border(1.dp, color, RoundedCornerShape(4.dp))
        )
        Spacer(modifier = Modifier.width(12.dp))
        Text(text = label, color = MaterialTheme.colorScheme.onSurface, fontSize = 13.sp)
    }
}

@com.squareup.moshi.JsonClass(generateAdapter = true)
data class MapEventDto(
    val id: String,
    val assetId: String?,
    val lat: Double,
    val lng: Double,
    val hitCount: Int,
    val category: String,
    val eventScope: String,
    val isSanctionsAction: Boolean,
    val azovVesselType: String?,
    val titleEn: String,
    val titleUk: String,
    val isSbsShadowFleetItem: Boolean,
    val markerIcon: String? = null
)

@com.squareup.moshi.JsonClass(generateAdapter = true)
data class MapRegionDto(
    val regionId: String,
    val lat: Double,
    val lng: Double,
    val defaultRadiusKm: Int,
    val fuelStressStatus: String,
    val fiscalStressStatus: String,
    val nameEn: String,
    val nameUk: String
)

@com.squareup.moshi.JsonClass(generateAdapter = true)
data class MapMaritimeDto(
    val maritimeAreaId: String,
    val lat: Double,
    val lng: Double,
    val defaultRadiusKm: Int,
    val theater: String,
    val nameEn: String,
    val nameUk: String
)

@SuppressLint("SetJavaScriptEnabled")
@Composable
private fun LeafletMapView(
    eventGroups: List<MapMarkerGroup>,
    regions: List<RegionEntity>,
    maritimeAreas: List<MaritimeAreaEntity>,
    regionAttackTotals: List<RegionAttackTotal>,
    fuelRestrictions: List<FuelRestrictionRegion>,
    regionalBudgetStress: List<RegionalBudgetStress>,
    showAttackTotals: Boolean,
    regionalLayer: String,
    selectedEventGroupId: String?,
    selectedRegionId: String?,
    selectedMaritimeId: String?,
    isUk: Boolean,
    isDarkTheme: Boolean,
    onEventClick: (String, String) -> Unit,
    onEventClusterClick: (Map<String, String>) -> Unit,
    onRegionClick: (String) -> Unit,
    onMaritimeAreaClick: (String) -> Unit,
    onAggregateRegionClick: (String) -> Unit,
    onMapClick: () -> Unit,
    zoomTrigger: Int,
    zoomAction: String?,
    onZoomActionConsumed: () -> Unit,
    modifier: Modifier = Modifier
) {
    val moshi = remember { Moshi.Builder().addLast(KotlinJsonAdapterFactory()).build() }
    val eventsAdapter = remember { moshi.adapter<List<MapEventDto>>(Types.newParameterizedType(List::class.java, MapEventDto::class.java)) }
    val regionsAdapter = remember { moshi.adapter<List<MapRegionDto>>(Types.newParameterizedType(List::class.java, MapRegionDto::class.java)) }
    val maritimeAdapter = remember { moshi.adapter<List<MapMaritimeDto>>(Types.newParameterizedType(List::class.java, MapMaritimeDto::class.java)) }
    val attackTotalsAdapter = remember { moshi.adapter<List<RegionAttackTotal>>(Types.newParameterizedType(List::class.java, RegionAttackTotal::class.java)) }
    val fuelRestrictionsAdapter = remember { moshi.adapter<List<FuelRestrictionRegion>>(Types.newParameterizedType(List::class.java, FuelRestrictionRegion::class.java)) }
    val budgetStressAdapter = remember { moshi.adapter<List<RegionalBudgetStress>>(Types.newParameterizedType(List::class.java, RegionalBudgetStress::class.java)) }

    val eventsDto = remember(eventGroups) {
        eventGroups.map { group ->
            val event = group.representative
            MapEventDto(
                group.id,
                event.assetId,
                event.lat,
                event.lng,
                group.hitCount,
                event.category,
                event.eventScope,
                event.isSanctionsAction(),
                group.azovVesselType?.name,
                event.titleEn,
                event.titleUk,
                event.category == "SHADOW_FLEET_DISRUPTION",
                group.markerIcon
            )
        }
    }
    val regionsDto = remember(regions) {
        regions.map { MapRegionDto(it.regionId, it.lat, it.lng, it.defaultRadiusKm, it.fuelStressStatus, it.fiscalStressStatus, it.nameEn, it.nameUk) }
    }
    val maritimeDto = remember(maritimeAreas) {
        maritimeAreas.map { MapMaritimeDto(it.maritimeAreaId, it.lat, it.lng, it.defaultRadiusKm, it.theater, it.nameEn, it.nameUk) }
    }

    val eventChunksJson = remember(eventsDto) {
        eventsDto.chunked(MAP_EVENT_CHUNK_SIZE).map(eventsAdapter::toJson)
    }
    val regionsJson = remember(regionsDto) { regionsAdapter.toJson(regionsDto) }
    val maritimeJson = remember(maritimeDto) { maritimeAdapter.toJson(maritimeDto) }
    val attackTotalsJson = remember(regionAttackTotals) { attackTotalsAdapter.toJson(regionAttackTotals) }
    val fuelRestrictionsJson = remember(fuelRestrictions) { fuelRestrictionsAdapter.toJson(fuelRestrictions) }
    val budgetStressJson = remember(regionalBudgetStress) { budgetStressAdapter.toJson(regionalBudgetStress) }

    var webViewRef by remember { mutableStateOf<WebView?>(null) }
    var isLoaded by remember { mutableStateOf(false) }

    LaunchedEffect(eventChunksJson, regionsJson, maritimeJson, attackTotalsJson, fuelRestrictionsJson, budgetStressJson, showAttackTotals, regionalLayer, selectedEventGroupId, selectedRegionId, selectedMaritimeId, isUk, isDarkTheme, isLoaded) {
        val webView = webViewRef
        if (webView != null && isLoaded) {
            webView.setBackgroundColor(
                if (isDarkTheme) android.graphics.Color.rgb(9, 13, 22)
                else android.graphics.Color.rgb(234, 240, 247)
            )
            webView.evaluateJavaScriptAndWait("setMapTheme($isDarkTheme);")
            webView.evaluateJavaScriptAndWait("beginMapEvents();")
            if (!showAttackTotals && regionalLayer == RegionalLayer.NONE.name) {
                eventChunksJson.forEach { chunk ->
                    webView.evaluateJavaScriptAndWait(
                        "appendMapEvents('${chunk.escapeForSingleQuotedJavaScript()}');"
                    )
                }
            }

            val js = "finishMapData('${regionsJson.escapeForSingleQuotedJavaScript()}', " +
                    "'${maritimeJson.escapeForSingleQuotedJavaScript()}', " +
                    "${if (selectedEventGroupId != null) "'$selectedEventGroupId'" else "null"}, " +
                    "${if (selectedRegionId != null) "'$selectedRegionId'" else "null"}, " +
                    "${if (selectedMaritimeId != null) "'$selectedMaritimeId'" else "null"}, $isUk, " +
                    "$showAttackTotals, '${attackTotalsJson.escapeForSingleQuotedJavaScript()}', " +
                    "'$regionalLayer', '${fuelRestrictionsJson.escapeForSingleQuotedJavaScript()}', " +
                    "'${budgetStressJson.escapeForSingleQuotedJavaScript()}');"
            webView.evaluateJavaScriptAndWait(js)
        }
    }

    LaunchedEffect(zoomTrigger) {
        val webView = webViewRef
        if (webView != null && isLoaded && zoomAction != null) {
            when (zoomAction) {
                "IN" -> webView.evaluateJavascript("zoomIn();", null)
                "OUT" -> webView.evaluateJavascript("zoomOut();", null)
                "RESET" -> webView.evaluateJavascript("resetView();", null)
            }
            onZoomActionConsumed()
        }
    }

    // Captured under different names: inside the bridge object below, a bare
    // `onEventClick(...)` would resolve to the member function itself (infinite recursion).
    // rememberUpdatedState keeps them current вЂ” the WebView factory runs only once, so plain
    // captures would forever point at the first composition's lambdas (with empty data lists).
    val eventClickHandler by rememberUpdatedState(onEventClick)
    val eventClusterClickHandler by rememberUpdatedState(onEventClusterClick)
    val regionClickHandler by rememberUpdatedState(onRegionClick)
    val maritimeClickHandler by rememberUpdatedState(onMaritimeAreaClick)
    val aggregateRegionClickHandler by rememberUpdatedState(onAggregateRegionClick)
    val mapClickHandler by rememberUpdatedState(onMapClick)

    AndroidView(
        factory = { ctx ->
            WebView(ctx).apply {
                webViewRef = this
                setBackgroundColor(
                    if (isDarkTheme) android.graphics.Color.rgb(9, 13, 22)
                    else android.graphics.Color.rgb(234, 240, 247)
                )
                setLayerType(android.view.View.LAYER_TYPE_HARDWARE, null)
                overScrollMode = android.view.View.OVER_SCROLL_NEVER
                settings.apply {
                    javaScriptEnabled = true
                    domStorageEnabled = true
                    loadWithOverviewMode = true
                    useWideViewPort = true
                }

                addJavascriptInterface(object {
                    private val markerFileName = Regex("(?:[a-z0-9_]+[.]png|legend/[a-z0-9-]+[.]webp)")

                    @android.webkit.JavascriptInterface
                    fun onEventClick(eventId: String, markerImage: String) {
                        if (markerFileName.matches(markerImage)) {
                            post { eventClickHandler(eventId, markerImage) }
                        }
                    }

                    @android.webkit.JavascriptInterface
                    fun onEventClusterClick(payload: String) {
                        val rows = runCatching { JSONArray(payload) }.getOrNull() ?: return
                        val markers = buildMap {
                            for (index in 0 until rows.length()) {
                                val row = rows.optJSONArray(index) ?: continue
                                val id = row.optString(0)
                                val image = row.optString(1)
                                if (id.isNotBlank() && markerFileName.matches(image)) put(id, image)
                            }
                        }
                        if (markers.isNotEmpty()) post { eventClusterClickHandler(markers) }
                    }

                    @android.webkit.JavascriptInterface
                    fun onRegionClick(regionId: String) {
                        regionClickHandler(regionId)
                    }

                    @android.webkit.JavascriptInterface
                    fun onMaritimeAreaClick(areaId: String) {
                        maritimeClickHandler(areaId)
                    }

                    @android.webkit.JavascriptInterface
                    fun onAggregateRegionClick(regionId: String) {
                        aggregateRegionClickHandler(regionId)
                    }

                    @android.webkit.JavascriptInterface
                    fun onMapClick() {
                        mapClickHandler()
                    }
                }, "AndroidBridge")

                webViewClient = object : WebViewClient() {
                    override fun onPageFinished(view: WebView?, url: String?) {
                        super.onPageFinished(view, url)
                        isLoaded = true
                    }

                    override fun onReceivedError(
                        view: WebView?,
                        request: android.webkit.WebResourceRequest?,
                        error: android.webkit.WebResourceError?
                    ) {
                        android.util.Log.e(
                            "MapWebView",
                            "load error ${error?.errorCode} ${error?.description} for ${request?.url}"
                        )
                    }
                }
                webChromeClient = object : WebChromeClient() {
                    override fun onConsoleMessage(message: android.webkit.ConsoleMessage): Boolean {
                        android.util.Log.d(
                            "MapWebView",
                            "[${message.messageLevel()}] ${message.message()} @${message.sourceId()}:${message.lineNumber()}"
                        )
                        return true
                    }
                }
                WebView.setWebContentsDebuggingEnabled(com.gysignalstudio.blackswan.BuildConfig.DEBUG)

                // Fully offline map: Leaflet + Natural Earth basemap are bundled in assets.
                loadUrl("file:///android_asset/map.html")
            }
        },
        modifier = modifier
    )
}

// Bilingual display label for a canonical event category. Data is canonicalized
// to the six map categories in the pipeline; any legacy value falls back to a
// readable form of the raw id.
fun categoryLabel(category: String, isUk: Boolean): String = when (category) {
    "FUEL_SUPPLY_DISRUPTION", "ENERGY_EXPORT_DISRUPTION" -> if (isUk) "Нафта" else "Oil"
    "MILITARY_ASSET_DISRUPTION" -> if (isUk) "Військові цілі" else "Military targets"
    "SHADOW_FLEET_DISRUPTION" -> if (isUk) "Тіньовий флот" else "Shadow fleet"
    "SHADOW_FLEET_SANCTIONS", "SANCTIONS_IMPACT" -> if (isUk) "Санкції" else "Sanctions"
    "VESSEL_SEIZURE_OR_DETENTION" -> if (isUk) "Арешт або затримання судна" else "Vessel seizure or detention"
    "VESSEL_DEREGISTRATION" -> if (isUk) "Зняття судна з реєстрації" else "Vessel deregistration"
    "VESSEL_INSPECTION" -> if (isUk) "Огляд судна" else "Vessel inspection"
    "VESSEL_FINE" -> if (isUk) "Штраф судну" else "Vessel fine"
    "MARITIME_ASSET_DISRUPTION" -> if (isUk) "Морський флот" else "Naval fleet"
    "INDUSTRIAL_DISRUPTION" -> if (isUk) "Промисловість" else "Industrial"
    "INFRASTRUCTURE_DISRUPTION" -> if (isUk) "Інфраструктура" else "Infrastructure"
    else -> category.replace("_", " ")
}
