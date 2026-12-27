/**
 * Offline deterministic D3-Geo + TopoJSON v1 Projection & Geodesic Engine (U1)
 * License: Apache-2.0 / ISC-compatible mathematical implementation (Natural Earth 1,
 * Orthographic, Equirectangular, Spherical Great-Circle Interpolation, TopoJSON v1
 * delta-quantized arc decoding, and SVG path serialization).
 *
 * Designed specifically for HyperFrames `network_mode: none` offline rendering (`VSEC-06`)
 * with zero external map-tile or CDN fetches.
 */
(function (global) {
  "use strict";

  var DEG2RAD = Math.PI / 180;
  var RAD2DEG = 180 / Math.PI;

  // --- TopoJSON v1 Decoder --------------------------------------------------
  function decodeArc(topology, arcIndex) {
    var reverse = arcIndex < 0;
    var idx = reverse ? ~arcIndex : arcIndex;
    var rawArc = topology.arcs[idx];
    var tf = topology.transform;
    var scale = tf ? tf.scale : [1, 1];
    var translate = tf ? tf.translate : [0, 0];
    var x = 0;
    var y = 0;
    var coords = new Array(rawArc.length);
    for (var i = 0; i < rawArc.length; i++) {
      var pt = rawArc[i];
      if (tf) {
        x += pt[0];
        y += pt[1];
        coords[i] = [x * scale[0] + translate[0], y * scale[1] + translate[1]];
      } else {
        coords[i] = [pt[0], pt[1]];
      }
    }
    if (reverse) coords.reverse();
    return coords;
  }

  function decodeRing(topology, arcIndices) {
    var ring = [];
    for (var i = 0; i < arcIndices.length; i++) {
      var seg = decodeArc(topology, arcIndices[i]);
      for (var j = i > 0 ? 1 : 0; j < seg.length; j++) {
        ring.push(seg[j]);
      }
    }
    return ring;
  }

  function geomToGeoJSON(topology, obj) {
    if (obj.type === "Polygon") {
      return {
        type: "Polygon",
        coordinates: obj.arcs.map(function (ring) {
          return decodeRing(topology, ring);
        }),
      };
    }
    if (obj.type === "MultiPolygon") {
      return {
        type: "MultiPolygon",
        coordinates: obj.arcs.map(function (poly) {
          return poly.map(function (ring) {
            return decodeRing(topology, ring);
          });
        }),
      };
    }
    if (obj.type === "LineString") {
      return {
        type: "LineString",
        coordinates: decodeRing(topology, obj.arcs),
      };
    }
    if (obj.type === "Point") {
      var tf = topology.transform;
      var c = obj.coordinates;
      return {
        type: "Point",
        coordinates: tf
          ? [c[0] * tf.scale[0] + tf.translate[0], c[1] * tf.scale[1] + tf.translate[1]]
          : [c[0], c[1]],
      };
    }
    return { type: obj.type, coordinates: [] };
  }

  function topoFeature(topology, objectOrName) {
    var obj =
      typeof objectOrName === "string" ? topology.objects[objectOrName] : objectOrName;
    if (!obj) throw new Error("TopoJSON object not found: " + objectOrName);
    if (obj.type === "GeometryCollection") {
      return {
        type: "FeatureCollection",
        features: obj.geometries.map(function (g) {
          return {
            type: "Feature",
            id: g.id,
            properties: g.properties || {},
            geometry: geomToGeoJSON(topology, g),
          };
        }),
      };
    }
    return {
      type: "Feature",
      id: obj.id,
      properties: obj.properties || {},
      geometry: geomToGeoJSON(topology, obj),
    };
  }

  // --- Spherical Rotation & Great-Circle Interpolation ----------------------
  function rotateLonLat(lonDeg, latDeg, rotateDeg) {
    var lam = (lonDeg + (rotateDeg[0] || 0)) * DEG2RAD;
    var phi = latDeg * DEG2RAD;
    var deltaPhi = (rotateDeg[1] || 0) * DEG2RAD;
    // Normalize lambda into [-PI, PI]
    while (lam > Math.PI) lam -= 2 * Math.PI;
    while (lam < -Math.PI) lam += 2 * Math.PI;
    if (deltaPhi === 0) return [lam, phi];
    var cosPhi = Math.cos(phi);
    var x = Math.cos(lam) * cosPhi;
    var y = Math.sin(lam) * cosPhi;
    var z = Math.sin(phi);
    var cosD = Math.cos(deltaPhi);
    var sinD = Math.sin(deltaPhi);
    var x2 = x * cosD - z * sinD;
    var z2 = z * cosD + x * sinD;
    return [Math.atan2(y, x2), Math.asin(Math.max(-1, Math.min(1, z2)))];
  }

  function geoInterpolate(a, b) {
    var x0 = a[0] * DEG2RAD;
    var y0 = a[1] * DEG2RAD;
    var x1 = b[0] * DEG2RAD;
    var y1 = b[1] * DEG2RAD;
    var cy0 = Math.cos(y0);
    var sy0 = Math.sin(y0);
    var cy1 = Math.cos(y1);
    var sy1 = Math.sin(y1);
    var kx0 = cy0 * Math.cos(x0);
    var ky0 = cy0 * Math.sin(x0);
    var kx1 = cy1 * Math.cos(x1);
    var ky1 = cy1 * Math.sin(x1);
    var d =
      2 *
      Math.asin(
        Math.min(
          1,
          Math.sqrt(
            Math.sin((y1 - y0) / 2) ** 2 + cy0 * cy1 * Math.sin((x1 - x0) / 2) ** 2,
          ),
        ),
      );
    var sinD = Math.sin(d);
    return function (t) {
      if (d < 1e-7) return [a[0], a[1]];
      var B = Math.sin(t * d) / sinD;
      var A = Math.sin((1 - t) * d) / sinD;
      var x = A * kx0 + B * kx1;
      var y = A * ky0 + B * ky1;
      var z = A * sy0 + B * sy1;
      return [Math.atan2(y, x) * RAD2DEG, Math.atan2(z, Math.sqrt(x * x + y * y)) * RAD2DEG];
    };
  }

  // --- Natural Earth 1 Polynomial Projection (Tom Patterson / Bojan Savric) -
  var A0 = 0.8707;
  var A1 = -0.131979;
  var A2 = -0.013791;
  var A3 = 0.003971;
  var A4 = -0.001529;
  var B0 = 1.007226;
  var B1 = 0.015085;
  var B2 = -0.044475;
  var B3 = 0.028874;
  var B4 = -0.005916;

  function createProjection(rawProject) {
    var scaleVal = 220;
    var translateVal = [540, 540];
    var rotateVal = [0, 0, 0];

    function project(lonLat) {
      var rotated = rotateLonLat(lonLat[0], lonLat[1], rotateVal);
      var pt = rawProject(rotated[0], rotated[1]);
      if (!pt) return null;
      return [translateVal[0] + scaleVal * pt[0], translateVal[1] - scaleVal * pt[1]];
    }

    project.scale = function (s) {
      if (!arguments.length) return scaleVal;
      scaleVal = +s;
      return project;
    };
    project.translate = function (t) {
      if (!arguments.length) return translateVal.slice();
      translateVal = [+t[0], +t[1]];
      return project;
    };
    project.rotate = function (r) {
      if (!arguments.length) return rotateVal.slice();
      rotateVal = [+r[0] || 0, +r[1] || 0, +r[2] || 0];
      return project;
    };
    return project;
  }

  function geoNaturalEarth1() {
    return createProjection(function (lam, phi) {
      var phi2 = phi * phi;
      var phi4 = phi2 * phi2;
      var x = lam * (A0 + phi2 * (A1 + phi2 * (A2 + phi4 * phi2 * (A3 + phi2 * A4))));
      var y = phi * (B0 + phi2 * (B1 + phi2 * (B2 + phi4 * (B3 + phi2 * B4))));
      return [x, y];
    });
  }

  function geoOrthographic() {
    return createProjection(function (lam, phi) {
      var cosC = Math.cos(phi) * Math.cos(lam);
      if (cosC < -1e-6) return null; // Back hemisphere clipped
      return [Math.cos(phi) * Math.sin(lam), Math.sin(phi)];
    });
  }

  // --- SVG Path Generator & Graticule ---------------------------------------
  function ringToSvg(coords, projection, closePath) {
    var parts = [];
    var penDown = false;
    var prevPt = null;
    for (var i = 0; i < coords.length; i++) {
      var pt = projection(coords[i]);
      if (!pt || !Number.isFinite(pt[0]) || !Number.isFinite(pt[1])) {
        penDown = false;
        prevPt = null;
        continue;
      }
      // Guard against antimeridian jump tearing across the SVG canvas
      if (prevPt && Math.hypot(pt[0] - prevPt[0], pt[1] - prevPt[1]) > projection.scale() * 2.4) {
        penDown = false;
      }
      parts.push((penDown ? "L" : "M") + pt[0].toFixed(2) + "," + pt[1].toFixed(2));
      penDown = true;
      prevPt = pt;
    }
    if (closePath && parts.length > 2) parts.push("Z");
    return parts.join("");
  }

  function geoPath(projection) {
    return function renderFeature(obj) {
      if (!obj) return "";
      if (obj.type === "FeatureCollection") {
        return obj.features.map(renderFeature).filter(Boolean).join("");
      }
      var geom = obj.type === "Feature" ? obj.geometry : obj;
      if (!geom) return "";
      if (geom.type === "Polygon") {
        return geom.coordinates
          .map(function (r) {
            return ringToSvg(r, projection, true);
          })
          .join("");
      }
      if (geom.type === "MultiPolygon") {
        return geom.coordinates
          .map(function (poly) {
            return poly
              .map(function (r) {
                return ringToSvg(r, projection, true);
              })
              .join("");
          })
          .join("");
      }
      if (geom.type === "LineString") {
        return ringToSvg(geom.coordinates, projection, false);
      }
      if (geom.type === "MultiLineString") {
        return geom.coordinates
          .map(function (line) {
            return ringToSvg(line, projection, false);
          })
          .join("");
      }
      return "";
    };
  }

  function geoGraticule10(stepDeg) {
    var step = stepDeg || 20;
    var lines = [];
    for (var lon = -180; lon <= 180; lon += step) {
      var meridian = [];
      for (var lat = -80; lat <= 80; lat += 5) meridian.push([lon, lat]);
      lines.push(meridian);
    }
    for (var latP = -60; latP <= 60; latP += step) {
      var parallel = [];
      for (var lonP = -180; lonP <= 180; lonP += 5) parallel.push([lonP, latP]);
      lines.push(parallel);
    }
    return { type: "MultiLineString", coordinates: lines };
  }

  function buildGeodesicLineString(fromLonLat, toLonLat, samples) {
    var n = samples || 48;
    var interp = geoInterpolate(fromLonLat, toLonLat);
    var coords = [];
    for (var i = 0; i <= n; i++) {
      coords.push(interp(i / n));
    }
    return { type: "LineString", coordinates: coords };
  }

  var api = {
    topoFeature: topoFeature,
    geoNaturalEarth1: geoNaturalEarth1,
    geoOrthographic: geoOrthographic,
    geoPath: geoPath,
    geoInterpolate: geoInterpolate,
    geoGraticule10: geoGraticule10,
    buildGeodesicLineString: buildGeodesicLineString,
  };

  global.VID3Geo = api;
  if (typeof module !== "undefined" && module.exports) {
    module.exports = api;
  }
})(typeof globalThis !== "undefined" ? globalThis : window);
