import { type PerspectiveCamera, Vector3 } from "three";
import { GuideScene } from "@gibhub/components/callout-map/guide-scene";
import type { MapFloors } from "@gibhub/lib/map-view-3d/map-floors";
import {
  decodeMapMesh,
  type MapMeshPart,
} from "@gibhub/lib/map-view-3d/map-mesh";
import { MapView, type ViewFrame } from "@gibhub/lib/map-view-3d/map-view";
import { createClock } from "@gibhub/components/match-event-timelapse/playback";
import type { SceneData } from "@gibhub/components/match-event-timelapse/scene-data";
import { TimelapseScene } from "@gibhub/components/match-event-timelapse/timelapse-scene";
import { TICK_MS } from "@gibhub/components/match-event-timelapse/track-samples";

/*
 * One picture of the guide in 3D: the map as the timelapse draws it, its players, and
 * routes and aims as the callout guides draw theirs. gen.py drives it a frame at a
 * time through window.guide and puts the words on afterwards, from the places of the
 * pins each frame returns.
 */

type Vec3 = [number, number, number];

type Setup = {
  width: number;
  height: number;
  /** The camera fits these, looking from `turn` degrees off the south, `slant` over the ground. */
  fit: Vec3[];
  turn: number;
  slant: number;
  fill: number;
  /** Nothing over this height is drawn. */
  cut: number;
  /** Pieces of the map by name: left out, or drawn see-through. */
  hidden: string[];
  seeThrough: string[];
  /** How tall players are drawn at least, against the timelapse's. */
  figures: number;
  players: {
    color: number;
    team: "alpha" | "beta";
    /** A sample every TICK_MS: x, y, z and yaw. */
    path: [number, number, number, number][];
  }[];
  pins: Vec3[];
};

type Frame = {
  ms: number;
  trailMs: number;
  routes: Parameters<GuideScene["setRoutes"]>[0];
  cones: Parameters<GuideScene["setCones"]>[0];
};

const frame = document.getElementById("frame")!;
const canvas = frame.querySelector("canvas")!;
const clock = createClock();
let view: MapView;
let timelapse: TimelapseScene;
let guide: GuideScene;
let setup: Setup | undefined;
let drawn: () => void = () => {};

async function load(): Promise<string> {
  const lightmap = new Image();
  lightmap.src = "model/trainyard.jpg";
  const [resp] = await Promise.all([
    fetch("model/trainyard.mesh"),
    lightmap.decode(),
  ]);
  if (!resp.ok) throw new Error(`no model: ${resp.status}`);
  const raw = resp.body!.pipeThrough(new DecompressionStream("gzip"));
  const parts = decodeMapMesh(await new Response(raw).arrayBuffer());
  view = new MapView({
    frame,
    canvas,
    onFrame: (f: ViewFrame) => {
      if (!setup) return false;
      // A figure is drawn as if it were farther off, so taller on the picture.
      timelapse.frame({ ...f, pxPerUnit: f.pxPerUnit / setup.figures });
      queueMicrotask(() => drawn());
      return false;
    },
    onMode: () => {},
    onUnfollow: () => {},
    onLost: () => {
      throw new Error("the graphics context was lost");
    },
  });
  view.setMesh({ parts, lightmap });
  timelapse = new TimelapseScene(view, clock, () => []);
  // Its floors are for painting areas, of which there are none here.
  guide = new GuideScene(view, {} as MapFloors);
  const gl = canvas.getContext("webgl2")!;
  const info = gl.getExtension("WEBGL_debug_renderer_info");
  return String(
    gl.getParameter(info ? info.UNMASKED_RENDERER_WEBGL : gl.RENDERER),
  );
}

/** Moves the camera until the points fill the picture, as gibhub's map stills do. */
function fit(camera: PerspectiveCamera, s: Setup) {
  const turn = (s.turn * Math.PI) / 180;
  const slant = (s.slant * Math.PI) / 180;
  const back = new Vector3(
    Math.sin(turn) * Math.cos(slant),
    -Math.cos(turn) * Math.cos(slant),
    Math.sin(slant),
  );
  const points = s.fit.map((p) => new Vector3(...p));
  const target = points
    .reduce((sum, p) => sum.add(p), new Vector3())
    .divideScalar(points.length);
  let distance = 10_000;
  const at = new Vector3();
  for (let i = 0; i < 16; i++) {
    camera.position.copy(target).addScaledVector(back, distance);
    camera.up.set(0, 0, 1);
    camera.lookAt(target);
    camera.updateMatrixWorld();
    let [x0, x1, y0, y1] = [Infinity, -Infinity, Infinity, -Infinity];
    for (const p of points) {
      at.copy(p).project(camera);
      x0 = Math.min(x0, at.x);
      x1 = Math.max(x1, at.x);
      y0 = Math.min(y0, at.y);
      y1 = Math.max(y1, at.y);
    }
    const half = distance * Math.tan((camera.fov * Math.PI) / 360);
    target
      .addScaledVector(
        new Vector3().setFromMatrixColumn(camera.matrixWorld, 0),
        ((x0 + x1) / 2) * half * camera.aspect,
      )
      .addScaledVector(
        new Vector3().setFromMatrixColumn(camera.matrixWorld, 1),
        ((y0 + y1) / 2) * half,
      );
    distance *= Math.max(x1 - x0, y1 - y0) / 2 / s.fill;
  }
  view.controls.lookFrom(
    target.clone().addScaledVector(back, distance),
    target,
  );
}

function start(s: Setup) {
  setup = s;
  frame.style.width = `${s.width}px`;
  frame.style.height = `${s.height}px`;
  view.setInset(0);
  const named = (names: string[]) => (p: MapMeshPart) =>
    names.includes(p.name ?? "");
  view.setSeeThrough(named(s.seeThrough));
  view.setCut(s.cut);
  guide.setCut(s.cut);
  fit(view.camera, s);

  const ticks = Math.max(2, ...s.players.map((p) => p.path.length)) + 1;
  const size = s.players.length * ticks;
  const samples: SceneData["samples"] = {
    playerIds: s.players.map((_, i) => String(i)),
    ticks,
    positions: new Float32Array(size * 3),
    yaw: new Float32Array(size),
    hp: new Uint8Array(size).fill(100),
    weapon: new Uint8Array(size),
    alive: new Uint8Array(size).fill(1),
    roundStarts: [0],
  };
  s.players.forEach((p, i) => {
    for (let tick = 0; tick < ticks; tick++) {
      const [x, y, z, yaw] = p.path[Math.min(tick, p.path.length - 1)];
      samples.positions.set([x, y, z], (i * ticks + tick) * 3);
      samples.yaw[i * ticks + tick] = yaw;
    }
  });
  timelapse.setData({
    players: s.players.map((p, i) => ({
      id: String(i),
      team: p.team,
      color: p.color,
    })),
    samples,
    events: [],
    flights: [],
    vehicles: [],
    roundStartsMs: [0],
  });
}

async function draw(f: Frame) {
  const s = setup!;
  clock.set(f.ms);
  timelapse.setOptions({
    layers: {
      names: false,
      trails: f.trailMs > 0,
      actions: false,
      kills: false,
      flights: false,
      objectives: false,
    },
    focus: new Set(),
    team: null,
    weapons: null,
    trailMs: f.trailMs,
    speed: 1,
    pinned: null,
  });
  guide.setRoutes(f.routes);
  guide.setCones(f.cones);
  const done = new Promise<void>((resolve) => (drawn = resolve));
  // The timelapse decides which pieces stand; the guide has its own list, set
  // after it in the same frame.
  view.showParts = () =>
    MapView.prototype.showParts.call(
      view,
      (p) => !s.hidden.includes(p.name ?? ""),
    );
  view.invalidate();
  await done;
  const url = canvas.toDataURL("image/png");
  const at = new Vector3();
  return {
    url,
    pins: s.pins.map((p) => {
      at.set(...p).project(view.camera);
      return [((at.x + 1) / 2) * s.width, ((1 - at.y) / 2) * s.height];
    }),
  };
}

Object.assign(window, { guide: { load, start, draw, tickMs: TICK_MS } });
