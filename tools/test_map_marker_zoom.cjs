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

test("dense records stay in stacks through maximum zoom and open the nearby list", () => {
    for (const count of [47, 103, 138]) {
        const { app, map, clusterClicks, eventClicks } = loadMap();
        const crowded = Array.from({ length: count }, (_, i) => event(`record-${i}`, 30 + 0.3 * i / (count - 1)));
        const other = event("existing-object", 30.8, 3);
        showEvents(app, [...crowded, other]);

        app.eventMarkers.cluster_0.layers[0].click();
        assert.equal(map.getZoom(), 5);
        assert.equal(clusterClicks.length, 0);
        map.setView(null, 8);
        for (const zoom of [8, 8.5, 9, 9.5]) {
            assert.equal(map.getZoom(), zoom);
            assert.ok(app.eventMarkers[other.id]);
            // Untyped records this dense never stand alone: each stack lists exactly its records.
            const stacks = Object.entries(app.eventMarkers).filter(([id]) => id !== other.id);
            assert.ok(stacks.length >= 1 && stacks.length <= 3, `zoom ${zoom}: ${stacks.length} stacks`);
            const listed = [];
            for (const [id, stack] of stacks) {
                assert.match(id, /^cluster_/);
                stack.layers[0].click();
                assert.equal(map.getZoom(), zoom);
                listed.push(...clusterClicks.at(-1).map(([recordId]) => recordId));
            }
            assert.deepEqual(listed.sort(), crowded.map(({ id }) => id).sort());
            if (zoom === 8) assert.ok(Math.abs(stacks[0][1].layers[0].location.lng - 30.15) < 0.0001);
            if (zoom < map.getMaxZoom()) app.zoomIn();
        }

        const [hitTarget, visual] = app.eventMarkers[other.id].layers;
        assert.match(visual.options.icon.options.html, /event-fire-count">3</);
        hitTarget.click();
        assert.deepEqual(eventClicks, [[other.id, "fire_marker.png"]]);

        showEvents(app, [crowded[0]]);
        assert.deepEqual(Object.keys(app.eventMarkers), [crowded[0].id]);
    }
});

test("vessel cluster placement still uses coordinates at the displayed zoom", () => {
    const { app, map } = loadMap();
    map.setView(null, map.getMaxZoom());
    showEvents(app, [
        event("vessel-a", 30, 1, "NAVAL_VESSEL_DAMAGE"),
        event("vessel-b", 30.08, 1, "NAVAL_VESSEL_DAMAGE")
    ]);
    const cluster = app.eventMarkers.cluster_0;
    assert.ok(cluster);
    const marker = cluster.layers[0];
    assert.match(marker.options.icon.options.html, /map_marker_warship_v2\.png/);
    assert.ok(Math.abs(marker.location.lng - 30.04) < 0.002);
});

test("a stack of a few objects spreads its types around the place and a type opens only its objects", () => {
    const { app, map, clusterClicks, eventClicks } = loadMap();
    // Objects of one city: two plants, a substation with two records, and an untyped building.
    const objects = [
        { ...event("plant-a", 48.43, 1, "INDUSTRIAL_DISRUPTION"), titleEn: "Factory", lat: 54.41 },
        { ...event("plant-b", 48.37, 1, "INDUSTRIAL_DISRUPTION"), titleEn: "Factory", lat: 54.31 },
        { ...event("substation", 48.27, 2), titleEn: "Substation", titleUk: "Електропідстанція", lat: 54.40 },
        { ...event("building", 48.33), titleEn: "Building", titleUk: "Будівля", lat: 54.48 }
    ];
    map.setView(null, 8);
    showEvents(app, objects);
    const stack = app.eventMarkers.cluster_0;
    const parts = Object.fromEntries(stack.parts.map(part => [part.image, part]));
    assert.deepEqual(Object.keys(parts).sort(), ["fire_marker.png", "legend/electricity.webp", "map_marker_factory.png"]);
    assert.deepEqual(Array.from(parts["map_marker_factory.png"].events, e => e.id), ["plant-a", "plant-b"]);
    assert.match(parts["map_marker_factory.png"].marker.options.icon.options.html, /event-stack-count">2</);  // objects
    assert.match(parts["legend/electricity.webp"].marker.options.icon.options.html, /event-fire-count">2</);  // records

    // Type icons sit on a ring around the place, clear of each other; untyped markers stay in the centre.
    const centre = map.latLngToLayerPoint(parts["fire_marker.png"].marker.location);
    const factory = map.latLngToLayerPoint(parts["map_marker_factory.png"].marker.location);
    const power = map.latLngToLayerPoint(parts["legend/electricity.webp"].marker.location);
    assert.ok(centre.distanceTo(factory) >= 30 && centre.distanceTo(power) >= 30 && factory.distanceTo(power) >= 34);

    // No connector lines between the place and its icons.
    assert.ok(stack.layers.every(layer => !String(layer.options.icon?.options.html || "").includes("<line")));

    parts["map_marker_factory.png"].marker.click();
    assert.deepEqual(clusterClicks.at(-1).map(([id]) => id), ["plant-a", "plant-b"]);
    parts["legend/electricity.webp"].marker.click();
    assert.deepEqual(eventClicks.at(-1), ["substation", "legend/electricity.webp"]);
    parts["fire_marker.png"].marker.click();
    assert.deepEqual(eventClicks.at(-1), ["building", "fire_marker.png"]);
    assert.equal(clusterClicks.length, 1);

    map.setView(null, map.getMaxZoom());  // zoomed in, every object has room of its own
    assert.deepEqual(Object.keys(app.eventMarkers).sort(), ["building", "plant-a", "plant-b", "substation"]);
    map.setView(null, 8);
    assert.ok(app.eventMarkers.cluster_0.parts);
});

test("a ring holds at most ten types and spreads only where it clears its neighbours", () => {
    const kinds = [
        ["Factory", "INDUSTRIAL_DISRUPTION"], ["РЛС", ""], ["ПЗРК", ""], ["Airbase", ""], ["Дронопорт", ""],
        ["Електропідстанція", ""], ["Залізничний вузол", ""], ["Хімічний завод", "INDUSTRIAL_DISRUPTION"],
        ["Спиртзавод", "INDUSTRIAL_DISRUPTION"], ["Commercial warehouse", ""], ["Oil depot", "FUEL_SUPPLY_DISRUPTION"],
        ["Ozon warehouse", ""]
    ];
    const place = (prefix, lng) => kinds.map(([title, category], i) =>
        ({ ...event(`${prefix}-${i}`, lng + i * 0.001, 1, category), titleEn: title, titleUk: title }));

    const { app, map } = loadMap();
    map.setView(null, 8);
    showEvents(app, place("a", 30));
    const parts = app.eventMarkers.cluster_0.parts;
    assert.equal(parts.length, 11);
    const centre = parts.find(part => part.image === "fire_marker.png");
    assert.equal(centre.events.length, 2);  // the two least frequent types beyond ten

    // Two such places about 90 px apart: their rings would collide, so they share one ring.
    showEvents(app, [...place("a", 30), ...place("b", 30.5)]);
    const shared = Object.values(app.eventMarkers);
    assert.equal(shared.length, 1);
    assert.equal(shared[0].parts.reduce((sum, part) => sum + part.events.length, 0), 24);

    // A crowded area (a 4x4 grid of such places, ~77 px apart): places never join, and where
    // even a compact ring has no room a place stays a stack.
    const grid = [];
    for (let row = 0; row < 4; row++) {
        for (let column = 0; column < 4; column++) {
            grid.push(...place(`g${row}${column}`, 30 + 0.42 * column).map(record => ({ ...record, lat: 45 + 0.3 * row })));
        }
    }
    // The four inner places have more neighbours than the crowd limit; the corner ones fewer.
    const layout = app.layoutMarkers(grid, 8);
    for (const id of ["g11", "g12", "g21", "g22"]) {
        const node = layout.find(item => item.events.some(record => record.id === `${id}-0`));
        assert.equal(node.level, "stack", id);
        assert.deepEqual(Array.from(node.events, record => record.id).sort(), place(id, 0).map(record => record.id).sort());
    }
    showEvents(app, grid);
    const stacks = Object.values(app.eventMarkers).filter(marker => !marker.parts);
    assert.ok(stacks.length >= 4);
    for (const stack of stacks) assert.match(stack.layers[0].options.icon.options.html, /event-stack-item/);

    // A small place ~127 px from a big one: with compact icons both rings fit side by side.
    const small = lng => [
        { ...event("s-0", lng, 1, "INDUSTRIAL_DISRUPTION"), titleEn: "Factory" },
        { ...event("s-1", lng + 0.001), titleEn: "РЛС", titleUk: "РЛС" }
    ];
    showEvents(app, [...place("a", 30), ...small(30.7)]);
    const rings = Object.values(app.eventMarkers).filter(marker => marker.parts);
    assert.deepEqual(rings.map(ring => ring.parts.length).sort((x, y) => x - y), [2, 11]);
    // ~109 px away there is no room for two rings: the small place joins the big one's ring.
    showEvents(app, [...place("a", 30), ...small(30.6)]);
    const joint = Object.values(app.eventMarkers);
    assert.equal(joint.length, 1);
    assert.equal(joint[0].parts.reduce((sum, part) => sum + part.events.length, 0), 14);
});

test("a busy place keeps one ring of its types from step to step, taking in the small places beside it", () => {
    const kinds = [
        ["Factory", "INDUSTRIAL_DISRUPTION"], ["РЛС", ""], ["ПЗРК", ""], ["Airbase", ""], ["Електропідстанція", ""],
        ["Залізничний вузол", ""], ["Commercial warehouse", ""], ["Oil depot", "FUEL_SUPPLY_DISRUPTION"], ["Ozon warehouse", ""]
    ];
    // Thirty records at a region's generalized point, four single objects 0.3-0.5° around it.
    const city = Array.from({ length: 30 }, (_, i) => {
        const [title, category] = kinds[i % kinds.length];
        return { ...event(`city-${String(i).padStart(2, "0")}`, 36.6, 1, category), titleEn: title, titleUk: title, lat: 50.6 };
    });
    const nearby = [[50.6, 37.1, 0], [50.75, 36.1, 4], [50.4, 36.2, 2], [50.9, 36.7, 6]].map(([lat, lng, kind], i) =>
        ({ ...event(`near-${i}`, lng, 1, kinds[kind][1]), titleEn: kinds[kind][0], titleUk: kinds[kind][0], lat }));
    const { app } = loadMap();
    for (const zoom of [6, 6.5, 7, 7.5, 8, 8.5, 9, 9.5]) {
        const nodes = app.layoutMarkers([...city, ...nearby], zoom);
        assert.ok(nodes.every(node => node.level !== "stack"), `zoom ${zoom}`);
        const ring = nodes.find(node => node.events.some(e => e.id === "city-00"));
        assert.equal(ring.level, "ring", `zoom ${zoom}`);
        assert.ok(city.every(record => ring.events.includes(record)), `zoom ${zoom}`);
        // Zoomed far enough in, the small places stand on their own beside the ring.
        if (zoom >= 8.5) assert.equal(ring.events.length, city.length, `zoom ${zoom}`);
    }
});

test("on the real map no two places overlap at any zoom step", () => {
    const { app } = loadMap();
    const groups = JSON.parse(readFileSync(join(__dirname, "../app/src/main/assets/map_event_groups.json"), "utf8")).groups;
    for (let zoom = 3; zoom <= 9.5; zoom += 0.5) {
        const started = Date.now();
        const nodes = app.layoutMarkers(groups, zoom);
        const took = Date.now() - started;
        assert.ok(took < 1500, `layout at zoom ${zoom} took ${took} ms`);
        assert.equal(nodes.reduce((count, node) => count + node.events.length, 0), groups.length);
        for (let i = 0; i < nodes.length; i++) {
            for (let j = i + 1; j < nodes.length; j++) {
                const need = nodes[i].radius + nodes[j].radius + 6;
                assert.ok(nodes[i].center.distanceTo(nodes[j].center) >= need - 0.01,
                    `zoom ${zoom}: ${nodes[i].events[0].id} overlaps ${nodes[j].events[0].id}`);
            }
        }
    }
});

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
