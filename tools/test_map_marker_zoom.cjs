const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const { join } = require("node:path");
const { test } = require("node:test");
const { runInNewContext } = require("node:vm");

// Leaflet only needs these browser globals to initialize its projection in Node.
global.window = { screen: {} };
global.document = { documentElement: { style: {} }, createElement: () => ({}) };
const leaflet = require("../app/src/main/assets/leaflet.js");
delete global.window;
delete global.document;

const html = readFileSync(join(__dirname, "../app/src/main/assets/map.html"), "utf8");
const script = html.match(/<script>([\s\S]*?)<\/script>/)[1];

function loadMap() {
    const mapHandlers = [];
    const clusterClicks = [];
    const eventClicks = [];
    let zoom;
    const map = {
        options: { zoomDelta: 0.5 },
        getMinZoom: () => 3,
        getMaxZoom: () => 9.5,
        getZoom: () => zoom,
        getContainer: () => ({ classList: { add() {}, remove() {} } }),
        on(name, handler) { if (name === "zoomend") mapHandlers.push(handler); },
        removeLayer() {},
        setView(_center, newZoom) {
            if (zoom !== newZoom) {
                zoom = newZoom;
                mapHandlers.forEach(handler => handler());
            }
            return this;
        },
        zoomIn() { this.setView(null, Math.min(this.getMaxZoom(), zoom + this.options.zoomDelta)); },
        project(latLng, atZoom = zoom) {
            return leaflet.CRS.EPSG3857.latLngToPoint(leaflet.latLng(latLng), atZoom);
        },
        unproject(point, atZoom = zoom) { return leaflet.CRS.EPSG3857.pointToLatLng(point, atZoom); },
        latLngToLayerPoint(latLng) { return this.project(latLng).round(); },
        layerPointToLatLng(point) { return this.unproject(point); }
    };
    function marker(location, options) {
        return {
            location, options,
            addTo() { return this; },
            bindTooltip() {},
            on(name, handler) { this[name] = handler; }
        };
    }
    const app = {
        L: { ...leaflet, map: () => map, canvas: () => ({}), marker, circle: marker, circleMarker: marker },
        BASEMAP: { countries: [], admin1: [] },
        window: { AndroidBridge: {
            onEventClusterClick: payload => clusterClicks.push(JSON.parse(payload)),
            onEventClick: (...args) => eventClicks.push(args)
        } }
    };
    runInNewContext(script, app);
    return { app, map, clusterClicks, eventClicks };
}

function showEvents(app, records) {
    app.beginMapEvents();
    app.appendMapEvents(JSON.stringify(records));
    app.finishMapData("[]", "[]", null, null, null, true, false, "[]", "NONE", "[]", "[]");
}

function event(id, lng, hitCount = 1, category = "EXAMPLE") {
    return { id, titleEn: id, titleUk: id, lat: 45, lng, hitCount, category };
}

test("marker artwork follows existing types and reaches event details", () => {
    const { app, map, eventClicks } = loadMap();
    map.setView(null, map.getMaxZoom());
    const cases = [
        ["Anti-submarine warship", "NAVAL_VESSEL_DAMAGE", "MARITIME", "map_marker_warship_v2.png"],
        ["Submarine", "NAVAL_VESSEL_DAMAGE", "MARITIME", "map_marker_submarine.png"],
        ["Cargo ship", "MARITIME_ASSET_DISRUPTION", "MARITIME", "map_marker_civilian_vessel.png"],
        ["Container ship", "SHADOW_FLEET_DISRUPTION", "MARITIME", "map_marker_civilian_vessel.png"],
        ["LNG carrier", "SHADOW_FLEET_DISRUPTION", "MARITIME", "map_marker_tanker.png"],
        ["Oil tanker damaged in port", "SHADOW_FLEET_DISRUPTION", "MARITIME", "map_marker_tanker.png"],
        ["Oil tanker terminal", "FUEL_SUPPLY_DISRUPTION", "PORT_INFRASTRUCTURE", "legend/port.webp"],
        ["Oil depot", "FUEL_SUPPLY_DISRUPTION", "", "loss_fuel_infrastructure_damaged_v3.png"],
        ["Civilian airport", "", "", "map_marker_airfield.png"],
        ["Airbase", "", "", "map_marker_airfield.png"],
        ["Літак", "", "MILITARY_AVIATION", "map_marker_airfield.png"],
        ["Дронопорт", "", "", "legend/droneport.webp"],
        ["РЛС", "", "", "legend/radar.webp"],
        ["ПЗРК", "", "", "legend/air-defense.webp"],
        ["Артилерійський склад боєприпасів", "", "", "map_marker_military_depot.png"],
        ["Commercial warehouse", "", "", "legend/logistics.webp"],
        ["Хімічний завод", "INDUSTRIAL_DISRUPTION", "", "map_marker_chemical_plant.png"],
        ["Спиртзавод", "INDUSTRIAL_DISRUPTION", "", "map_marker_distillery.png"],
        ["Factory", "INDUSTRIAL_DISRUPTION", "", "map_marker_factory.png"],
        ["Електропідстанція", "", "", "legend/electricity.webp"],
        ["Залізничний вузол", "", "", "legend/railway.webp"],
        ["Railway bridge", "", "", "map_marker_bridge.png"],
        ["Регулярний звіт", "OFFICIAL_STATEMENT", "", "map_marker_information.png"],
        ["Ozon warehouse", "", "", "legend/ozon.webp"],
        ["Other event", "", "", "fire_marker.png"]
    ];
    for (const [title, category, scope, asset] of cases) {
        const record = { ...event("sample", 30, 1, category), titleEn: title, titleUk: title, eventScope: scope };
        showEvents(app, [record]);
        const [hitTarget, visual] = app.eventMarkers.sample.layers;
        assert.ok(visual.options.icon.options.html.includes(`src="${asset}"`), title);
        assert.ok(readFileSync(join(__dirname, "../app/src/main/assets", asset)).length, asset);
        hitTarget.click();
        assert.deepEqual(eventClicks.at(-1), [record.id, asset]);
    }
});

test("fuel layer adds the approved icon alongside the existing metric", () => {
    const { app, map } = loadMap();
    map.setView(null, 8);
    const region = { regionId: "sample", regionNameUk: "Example", lat: 45, lng: 30, severity: 4 };
    app.finishMapData("[]", "[]", null, null, null, true, false, "[]", "FUEL_RESTRICTIONS", JSON.stringify([region]), "[]");
    const label = app.aggregateRegionLabels.sample.options.icon.options.html;
    assert.ok(label.includes('src="map_marker_fuel_crisis.png"'));
    assert.ok(label.includes(">4</span>"));
});
