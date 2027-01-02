/**
 * Preview cards (1200×630 SVG): a close-up of an area, its parts in colors, beside its officials and others who
 * represent it; or an official, a map of where they're elected, and a timeline of their seats.
 */
import { shownAt } from '../areas'
import { interstate, KIND, STATE_DISTRICTS } from '../kinds'
import { elected, fmtDate, listed, officeTitle, personHeadline, personParty, roleTitles, sortTerms, status, tenure, today, ymd } from '../terms'
import type { Area, AreaResponse, Contact, PersonResponse, Term } from '../types'
import { around, bounds, pathD, projector, rings, type Bounds, type Box, type Project, type Shape, type Shapes } from './shapes'
import { ACCENT, BG, EDGE, H, INK, MUTED, PANEL, W, clip, r1, rect, text, textWidth, wrap } from './svg'

export interface CardOpts {
  /** The page's address, shown at the bottom: "electeds.hccs.dev/nj/hudson". */
  url: string
  /** Person id → their photo, as a `data:` URL. */
  photos?: Map<string, string>
}

const MAP = { x: 40, y: 40, w: 500, h: 550 }
const X = 584
const TEXT_W = W - X - 48
/** The lowest a list's rows reach, above the address. */
const BOTTOM = H - 92

/** Where a map is drawn in its panel. */
const BOX = { x: MAP.x + 20, y: MAP.y + 20, w: MAP.w - 40, h: MAP.h - 40 }
/** The share of a zoomed map's width or height its focus takes up. */
const ZOOM = 0.25
const LAND = '#27313a'
const BORDER = '#6b7883'

/** Fills for an area's parts, on the dark panel. */
export const PALETTE = [
  '#5b8def', '#e8a33d', '#d1637a', '#7bc46c', '#a07be0', '#e57f4f',
  '#4fb8d9', '#c9b84a', '#d47fc2', '#8fa1b3', '#6fcf97', '#b5825a',
]

/** A fill for each part, unlike its neighbours' (parts whose bounds meet) while the palette lasts; biggest first. */
export function colorParts(parts: { id: string, b: Bounds }[]): Map<string, string> {
  const size = ([w, s, e, n]: Bounds) => (e - w) * (n - s)
  const near = (a: Bounds, b: Bounds) => a[0] <= b[2] && b[0] <= a[2] && a[1] <= b[3] && b[1] <= a[3]
  const out = new Map<string, string>()
  for (const p of [...parts].sort((a, b) => size(b.b) - size(a.b) || a.id.localeCompare(b.id))) {
    const used = new Set(parts.filter(q => out.has(q.id) && near(p.b, q.b)).map(q => out.get(q.id)))
    out.set(p.id, PALETTE.find(c => !used.has(c)) ?? PALETTE[out.size % PALETTE.length])
  }
  return out
}

/** `focus` filled, among its siblings, within its parent (or if `zoom`, the part around it); null if it has no outline. */
function map(shapes: Shapes, focus: string, siblings: string[], parent: string | null, zoom = false): string | null {
  const f = shapes.get(focus)
  if (!f) return null
  const p = parent ? shapes.get(parent) : undefined
  const extent = !p ? bounds(f) : zoom ? around(bounds(f), bounds(p), ZOOM, BOX) : bounds(p)
  const project = projector(extent, BOX)
  const others = siblings.map(id => shapes.get(id)).filter((s): s is Shape => !!s && s.id !== focus)
  return [
    `<clipPath id="map">${rect(MAP.x, MAP.y, MAP.w, MAP.h, PANEL, 14)}</clipPath>`,
    rect(MAP.x, MAP.y, MAP.w, MAP.h, PANEL, 14),
    '<g clip-path="url(#map)">',
    p && `<path d="${pathD(p, project)}" fill="${LAND}" stroke="${BORDER}" stroke-width="1.5" stroke-linejoin="round"/>`,
    `<path d="${others.map(s => pathD(s, project)).join('')}" fill="${LAND}" stroke="${EDGE}" stroke-width="1" stroke-linejoin="round"/>`,
    `<path d="${pathD(f, project)}" fill="${ACCENT}" fill-opacity="0.85" stroke="${ACCENT}" stroke-width="2" stroke-linejoin="round"/>`,
    '</g>',
  ].filter(Boolean).join('')
}

/** A part's name inside its parent's: "Ward E", not "Jersey City Ward E". */
/** "Ward E" in Jersey City, "Morris" in New Jersey. */
const partName = (part: Pick<Area, 'name'>, whole: Pick<Area, 'name'>) =>
  part.name.replace(`${whole.name} `, '').replace(/ County$/, '')

const PAD = 16
const SMALL = { w: 150, h: 150 }

/** The share of `box` that `f` covers, sampled on a grid of 8×8 points. */
function cover(f: Shape, project: Project, box: Box): number {
  const polys = rings(f.geometry).map(r => r.map(project))
  let hit = 0
  for (let i = 0.5; i < 8; i++) {
    for (let j = 0.5; j < 8; j++) {
      const [x, y] = [box.x + box.w * i / 8, box.y + box.h * j / 8]
      let inside = false
      for (const ring of polys) {
        for (let a = 0, b = ring.length - 1; a < ring.length; b = a++) {
          const [[xa, ya], [xb, yb]] = [ring[a], ring[b]]
          if ((ya > y) !== (yb > y) && x < (xb - xa) * (y - ya) / (yb - ya) + xa) inside = !inside
        }
      }
      if (inside) hit++
    }
  }
  return hit / 64
}

/** Where to name a shape: its largest ring's centroid, as projected (its bounds' middle can be in a neighbour). */
function centroid(pts: [number, number][]): { a: number, x: number, y: number } {
  let a = 0, cx = 0, cy = 0
  for (let i = 0, j = pts.length - 1; i < pts.length; j = i++) {
    const cross = pts[j][0] * pts[i][1] - pts[i][0] * pts[j][1]
    a += cross
    cx += (pts[j][0] + pts[i][0]) * cross
    cy += (pts[j][1] + pts[i][1]) * cross
  }
  return { a, x: cx / (3 * a), y: cy / (3 * a) }
}

/** Whether a point is in a shape's projected rings (even-odd: holes are out). */
function within(rs: [number, number][][], [x, y]: [number, number]): boolean {
  let odd = false
  for (const pts of rs) {
    for (let i = 0, j = pts.length - 1; i < pts.length; j = i++) {
      const [[xi, yi], [xj, yj]] = [pts[i], pts[j]]
      if ((yi > y) !== (yj > y) && x < xi + (y - yi) * (xj - xi) / (yj - yi)) odd = !odd
    }
  }
  return odd
}

const GRID = 16

/**
 * Where to name a part, and the width and height there's room for: the centroid of its biggest piece and its extent, if
 * that's in `own` (the area the close-up is of); else, for a part only partly in it (a county the Port District takes in
 * some of), the middle of the points of a grid over it that are in both, and theirs. Null if none are.
 */
export function labelPoint(f: Shape, own: Shape, project: Project): { at: [number, number], room: [number, number] } | null {
  const part = rings(f.geometry).map(ring => ring.map(project))
  const outline = rings(own.geometry).map(ring => ring.map(project))
  let best = { a: 0, x: 0, y: 0 }
  for (const pts of part) {
    const c = centroid(pts)
    if (Math.abs(c.a) > Math.abs(best.a)) best = c
  }
  const extent = (pts: [number, number][]): [number, number, number, number] => {
    let [x0, y0, x1, y1] = [Infinity, Infinity, -Infinity, -Infinity]
    for (const [x, y] of pts) [x0, y0, x1, y1] = [Math.min(x0, x), Math.min(y0, y), Math.max(x1, x), Math.max(y1, y)]
    return [x0, y0, x1, y1]
  }
  const [x0, y0, x1, y1] = extent(part.flat())
  const center: [number, number] = [best.x, best.y]
  if (within(outline, center)) return { at: center, room: [x1 - x0, y1 - y0] }
  const [dx, dy] = [(x1 - x0) / GRID, (y1 - y0) / GRID]
  const hits: [number, number][] = []
  for (let i = 0.5; i < GRID; i++) {
    for (let j = 0.5; j < GRID; j++) {
      const p: [number, number] = [x0 + dx * i, y0 + dy * j]
      if (within(part, p) && within(outline, p)) hits.push(p)
    }
  }
  if (!hits.length) return null
  const mid = [hits.reduce((t, p) => t + p[0], 0) / hits.length, hits.reduce((t, p) => t + p[1], 0) / hits.length]
  const at = hits.reduce((b, p) => Math.hypot(p[0] - mid[0], p[1] - mid[1]) < Math.hypot(b[0] - mid[0], b[1] - mid[1]) ? p : b)
  const [h0, k0, h1, k1] = extent(hits)
  return { at, room: [h1 - h0 + dx, k1 - k0 + dy] }
}

/** The panel's corners, for the small map. */
const CORNERS: Box[] = [[0, 1], [0, 0], [1, 0], [1, 1]].map(([right, bottom]) => ({
  x: right ? MAP.x + MAP.w - PAD - SMALL.w : MAP.x + PAD,
  y: bottom ? MAP.y + MAP.h - PAD - SMALL.h : MAP.y + PAD,
  ...SMALL,
}))

/**
 * Where the close-up goes, and the small map: in the corner the area covers least; if it covers some of each, beside
 * it, bottom left: the close-up narrowed (if it is tall) or shortened to make room.
 */
function layout(f: Shape): { project: Project, small: Box } {
  const whole = projector(bounds(f), BOX)
  const [best] = CORNERS.map(c => ({ c, share: cover(f, whole, c) })).sort((a, b) => a.share - b.share)
  if (best.share < 0.03) return { project: whole, small: best.c }
  const side = SMALL.w + PAD
  const [w, s, e, n] = bounds(f)
  const tall = (n - s) / (e - w) > BOX.h / BOX.w
  const box = tall ? { ...BOX, x: BOX.x + side, w: BOX.w - side } : { ...BOX, h: BOX.h - SMALL.h - PAD }
  return { project: projector(bounds(f), box), small: CORNERS[0] }
}

export interface Panel {
  svg: string
  /** Each part's fill, by area id. */
  colors: Map<string, string>
}

/**
 * The area filling the panel, its `parts` (towns, wards) in colors and named where there's room, `lit` ones brighter
 * and the rest dimmed; in a corner, where it is in `parent` among `siblings`. Null if it has no outline.
 */
function closeUp(
  shapes: Shapes,
  area: Area,
  parts: Pick<Area, 'id' | 'name'>[],
  parent: Area | null,
  siblings: string[],
  lit: string[] = [],
): Panel | null {
  const f = shapes.get(area.id)
  if (!f) return null
  const { project, small: corner } = layout(f)
  const own = pathD(f, project)
  const drawn = parts.flatMap(a => {
    const s = shapes.get(a.id)
    return s && a.id !== area.id ? [{ a, s }] : []
  })
  const colors = colorParts(drawn.map(({ a, s }) => ({ id: a.id, b: bounds(s) })))
  const on = new Set(lit)
  const dim = (id: string) => on.size > 0 && !on.has(id)
  const fills = drawn.map(({ a, s }) => dim(a.id)
    ? `<path d="${pathD(s, project)}" fill="${LAND}" stroke="${EDGE}" stroke-width="1" stroke-linejoin="round"/>`
    : `<path d="${pathD(s, project)}" fill="${colors.get(a.id)}" fill-opacity="${on.has(a.id) ? 0.8 : 0.45}" stroke="${BG}" stroke-width="1.25" stroke-linejoin="round"/>`)
  // Lit areas that aren't among the parts (a town inside a district whose parts are wards, say): outlined on top.
  const extra = lit.filter(id => id !== area.id && !drawn.some(d => d.a.id === id)).flatMap(id => shapes.get(id) ?? [])
  const outlines = [...drawn.filter(({ a }) => on.has(a.id)).map(({ s }) => s), ...extra]
  // Names where they fit, lit parts' first, then the biggest; none over another.
  const placed: Box[] = []
  const labels = drawn
    .flatMap(({ a, s }) => {
      const spot = labelPoint(s, f, project)
      return spot ? [{ a, ...spot }] : []
    })
    .sort((p, q) => Number(on.has(q.a.id)) - Number(on.has(p.a.id)) || q.room[0] * q.room[1] - p.room[0] * p.room[1])
    .flatMap(({ a, at: [px, py], room: [w, h] }) => {
      const name = partName(a, area)
      // There, else smaller, else a line above or below it.
      for (const size of [16, 13].filter(z => w >= textWidth(name, z, 600) + 6 && h >= z * 1.6)) {
        for (const dy of [0, -1.1, 1.1]) {
          const [cx, cy] = [px, py + dy * size]
          const tw = textWidth(name, size, 600)
          // From the capitals' tops to the descenders' bottoms, around the baseline at cy + size / 3.
          const box = { x: cx - tw / 2 - 2, y: cy - size * 0.4, w: tw + 4, h: size * 0.93 }
          if (placed.some(b => b.x < box.x + box.w && box.x < b.x + b.w && b.y < box.y + box.h && box.y < b.y + b.h)) continue
          placed.push(box)
          return [text(cx, cy + size / 3, name, size, { fill: dim(a.id) ? MUTED : INK, weight: 600, anchor: 'middle', halo: BG })]
        }
      }
      return []
    })
  const out = [
    `<clipPath id="map">${rect(MAP.x, MAP.y, MAP.w, MAP.h, PANEL, 14)}</clipPath>`,
    `<clipPath id="own"><path d="${own}"/></clipPath>`,
    rect(MAP.x, MAP.y, MAP.w, MAP.h, PANEL, 14),
    '<g clip-path="url(#map)">',
    `<path d="${own}" fill="${ACCENT}" fill-opacity="${drawn.length ? (on.size ? 0.06 : 0.12) : 0.3}"/>`,
    `<g clip-path="url(#own)">${fills.join('')}</g>`,
    extra.length ? `<path d="${extra.map(s => pathD(s, project)).join('')}" fill="${ACCENT}" fill-opacity="0.5"/>` : '',
    `<path d="${own}" fill="none" stroke="${ACCENT}" stroke-width="2.5" stroke-linejoin="round"/>`,
    outlines.length ? `<path d="${outlines.map(s => pathD(s, project)).join('')}" fill="none" stroke="${INK}" stroke-width="2" stroke-linejoin="round"/>` : '',
    ...labels,
    '</g>',
  ]
  const p = parent && shapes.get(parent.id)
  if (p) {
    const box = { x: corner.x + 8, y: corner.y + 8, w: corner.w - 16, h: corner.h - 16 }
    const small = projector(STATE_DISTRICTS.includes(area.kind) ? around(bounds(f), bounds(p), 0.3, box) : bounds(p), box)
    const others = siblings.map(id => shapes.get(id)).filter((s): s is Shape => !!s && s.id !== area.id)
    out.push(
      `<clipPath id="corner"><rect x="${corner.x}" y="${corner.y}" width="${corner.w}" height="${corner.h}" rx="8"/></clipPath>`,
      `<rect x="${corner.x}" y="${corner.y}" width="${corner.w}" height="${corner.h}" rx="8" fill="${BG}" stroke="${EDGE}"/>`,
      '<g clip-path="url(#corner)">',
      `<path d="${pathD(p, small)}" fill="${LAND}" stroke="${BORDER}" stroke-width="1" stroke-linejoin="round"/>`,
      `<path d="${others.map(s => pathD(s, small)).join('')}" fill="none" stroke="${EDGE}" stroke-width="0.75" stroke-linejoin="round"/>`,
      `<path d="${pathD(f, small)}" fill="${ACCENT}" stroke="${ACCENT}" stroke-width="1" stroke-linejoin="round"/>`,
      '</g>',
    )
  }
  return { svg: out.join(''), colors }
}

/** The close-up, or if the area has no outline, where it is (or its parent, if that has none either). */
function areaMap(r: AreaResponse, parts: Pick<Area, 'id' | 'name'>[], siblings: Area[], shapes: Shapes, lit: string[] = []): Panel {
  const [parent, grandparent] = r.ancestors.slice().reverse()
  const up = closeUp(shapes, r.area, parts, parent ?? null, siblings.map(a => a.id), lit)
  if (up) return up
  const svg = map(shapes, r.area.id, siblings.map(a => a.id), parent?.id ?? null, STATE_DISTRICTS.includes(r.area.kind))
    ?? (parent && map(shapes, parent.id, [], grandparent?.id ?? null))
    ?? ''
  return { svg, colors: new Map() }
}

/** Initials, for someone without a photo: "Craig Guy" → "CG". */
const initials = (name: string) => {
  const words = name.replace(/"[^"]*"|\b(Jr|Sr|II|III|IV)\b\.?/g, '').split(/\s+/).filter(w => /^\p{Lu}/u.test(w))
  return `${words[0]?.[0] ?? ''}${words.at(-1)?.[0] ?? ''}`
}

/** A photo in a circle, or their initials; `ring`, the color of the part they represent. */
function avatar(id: string, name: string, cx: number, cy: number, r: number, photos: Map<string, string> | undefined, n: number, ring?: string): string {
  const photo = photos?.get(id)
  const edge = ring ? `<circle cx="${r1(cx)}" cy="${r1(cy)}" r="${r1(r + 2.5)}" fill="none" stroke="${ring}" stroke-width="3"/>` : ''
  if (!photo) {
    return `<circle cx="${r1(cx)}" cy="${r1(cy)}" r="${r}" fill="${EDGE}"/>` + text(cx, cy + r * 0.3, initials(name), r * 0.8, { fill: INK, weight: 600, anchor: 'middle' }) + edge
  }
  // Photos are 4 wide to 5 high, the face in the top square.
  return `<clipPath id="av${n}"><circle cx="${r1(cx)}" cy="${r1(cy)}" r="${r}"/></clipPath>`
    + `<image href="${photo}" x="${r1(cx - r)}" y="${r1(cy - r)}" width="${2 * r}" height="${2.5 * r}" clip-path="url(#av${n})" preserveAspectRatio="xMidYMin slice"/>`
    + edge
}

/** A list's size: columns, row height, avatar radius, and the name's and title's font sizes. */
export interface Size { cols: number, row: number, r: number, name: number, sub: number }

/** Biggest first; a card uses the biggest its list fits at. */
export const SIZES: Size[] = [
  { cols: 1, row: 72, r: 30, name: 24, sub: 17 },
  { cols: 2, row: 62, r: 26, name: 20, sub: 15 },
  { cols: 2, row: 52, r: 22, name: 18, sub: 14 },
  { cols: 2, row: 44, r: 19, name: 17, sub: 13 },
]
/** A group's heading. */
const LABEL = 32
/** A strip of faces: cells across, and each one's height. */
const STRIP = { cols: 6, row: 72, r: 22 }

export interface Group {
  label?: string
  terms: Term[]
  /** Faces and last names only, in a strip. */
  strip?: boolean
}

const rowsOf = (n: number, cols: number) => Math.ceil(n / cols)
const groupHeight = (g: Group, s: Size) =>
  (g.label ? LABEL : 0) + (g.strip ? rowsOf(g.terms.length, STRIP.cols) * STRIP.row : rowsOf(g.terms.length, s.cols) * s.row)

/**
 * Lay out `groups` (an area's own officials, then others) in `room` px: all of them, as rows at the biggest size that
 * fits; else the later groups as strips of faces; else as many as fit at the smallest size, the later groups (as
 * strips) cut first. `cut`: how many were left out.
 */
export function fitGroups(groups: Group[], room: number): { size: Size, groups: Group[], cut: number } {
  const total = (gs: Group[], s: Size) => gs.reduce((h, g) => h + groupHeight(g, s), 0)
  for (const size of SIZES) if (total(groups, size) <= room) return { size, groups, cut: 0 }
  const [first, ...rest] = groups
  const strips = rest.map(g => ({ ...g, strip: true }))
  for (const size of SIZES) if (total([first, ...strips], size) <= room) return { size, groups: [first, ...strips], cut: 0 }
  const size = SIZES.at(-1)!
  let left = room
  let cut = 0
  const out: Group[] = []
  groups.forEach((g, i) => {
    const strip = i > 0
    const [cols, row] = strip ? [STRIP.cols, STRIP.row] : [size.cols, size.row]
    const head = g.label ? LABEL : 0
    const n = Math.min(g.terms.length, Math.max(0, Math.floor((left - head) / row)) * cols)
    if (n > 0) {
      out.push({ ...g, terms: g.terms.slice(0, n), strip })
      left -= head + rowsOf(n, cols) * row
    }
    cut += g.terms.length - n
  })
  return { size, groups: out, cut }
}

/** "18 yrs" for a term with a known start, else ''. */
const served = (t: Term, at: string) => status(t, at) === 'current' && t.since ? tenure(t.since, at) : ''

/** The groups as laid out, from `y0`: rows of photo, name, title and time in office; or strips of faces. */
function drawGroups(groups: Group[], size: Size, here: string, at: string, y0: number, o: CardOpts, colors: Map<string, string>): string {
  let y = y0
  let n = 0
  const out: string[] = []
  for (const g of groups) {
    if (g.label) {
      const lw = textWidth(g.label, 15, 600)
      out.push(
        text(X, y + 20, g.label, 15, { fill: MUTED, weight: 600 }),
        `<line x1="${r1(X + lw + 10)}" y1="${y + 15}" x2="${X + TEXT_W}" y2="${y + 15}" stroke="${EDGE}"/>`,
      )
      y += LABEL
    }
    if (g.strip) {
      const cw = TEXT_W / STRIP.cols
      g.terms.forEach((t, i) => {
        const cx = X + (i % STRIP.cols) * cw + cw / 2
        const top = y + Math.floor(i / STRIP.cols) * STRIP.row
        out.push(
          avatar(t.person.id, t.person.label, cx, top + STRIP.r + 2, STRIP.r, o.photos, n++, colors.get(t.seat.area_id)),
          text(cx, top + 2 * STRIP.r + 22, clip(t.person.last_name, cw - 6, 14, 600), 14, { fill: status(t, at) === 'upcoming' ? ACCENT : INK, weight: 600, anchor: 'middle' }),
        )
      })
      y += rowsOf(g.terms.length, STRIP.cols) * STRIP.row
      continue
    }
    const { cols, row, r } = size
    const colW = TEXT_W / cols
    const rows = rowsOf(g.terms.length, cols)
    g.terms.forEach((t, i) => {
      const col = Math.floor(i / rows)
      const left = X + col * colW
      const cy = y + (i % rows) * row + row / 2
      const tx = left + 2 * r + 12
      const w = colW - (tx - left) - (col < cols - 1 ? 14 : 0)
      const soon = status(t, at) === 'upcoming'
      const title = shortTitle(t, here)
      const time = served(t, at)
      const tw = time ? textWidth(time, size.sub, 600) + 8 : 0
      out.push(
        avatar(t.person.id, t.person.label, left + r, cy, r, o.photos, n++, colors.get(t.seat.area_id)),
        text(tx, cy - 3, clip(t.person.label, w - tw, size.name, 600), size.name, { weight: 600 }),
        time ? text(tx + w, cy - 3, time, size.sub, { fill: MUTED, weight: 600, anchor: 'end' }) : '',
        text(tx, cy + size.sub + 2, clip(soon ? `${title}, from ${fmtDate(t.start_date!)}` : title, w, size.sub), size.sub, { fill: soon ? ACCENT : MUTED }),
      )
    })
    y += rows * row
  }
  return out.join('')
}

function frame(body: string, { url }: CardOpts, more = 0): string {
  const tail = more ? `+ ${more} more` : ''
  const tw = tail ? textWidth(tail, 20, 600) + 24 : 0
  return [
    `<svg xmlns="http://www.w3.org/2000/svg" width="${W}" height="${H}" viewBox="0 0 ${W} ${H}">`,
    rect(0, 0, W, H, BG),
    body,
    text(X, H - 44, clip(url, TEXT_W - tw, 20, 600), 20, { fill: MUTED, weight: 600 }),
    tail ? text(X + TEXT_W, H - 44, tail, 20, { fill: ACCENT, weight: 600, anchor: 'end' }) : '',
    '</svg>',
  ].join('')
}

/** Title and subtitle lines, from `x` and `y` in `width`; returns the next free `y`. */
function heading(title: string, subtitle: string, { x = X, y = 100, width = TEXT_W, size = 48 } = {}): { svg: string, y: number } {
  const out: string[] = []
  for (const line of wrap(title, width, size, 600, 2)) {
    out.push(text(x, y, line, size, { weight: 600 }))
    y += size + 8
  }
  y -= 16
  for (const line of wrap(subtitle, width, 24, 400, 2)) {
    out.push(text(x, y, line, 24, { fill: MUTED }))
    y += 32
  }
  return { svg: out.join(''), y: y + 24 }
}

/**
 * What a term's holder is called on the page of the area `here`: "Mayor", "Ward E", "District 5, Chair" on their
 * jurisdiction's, "Commissioner, Chair" on their own district's.
 */
export function shortTitle(t: Term, here: string): string {
  const roles = roleTitles(t.roles)
  const j = t.office.jurisdiction.name
  const own = t.seat.id === t.office.id || (t.seat.area_id === here && here !== t.office.jurisdiction_id)
    ? officeTitle(t.office.type, t.office.name, j).replace(`${j} `, '').replace(` of ${j}`, '').replace(` from ${j}`, '')
    : t.seat.label
  // At-large says nothing that "Mayor" or "Council President" doesn't.
  return roles.length && t.seat.area_id === t.office.jurisdiction_id ? roles.join(', ') : [own, ...roles].join(', ')
}

/**
 * "Ward · Jersey City, Hudson County"; "Congressional district · New Jersey · 1993–2003"; "Port District · New York and
 * New Jersey"; "Two states" (New York and New Jersey, not named twice).
 */
export function areaSubtitle(r: AreaResponse): string {
  const up = r.ancestors.filter(a => a.kind !== 'state').reverse().map(a => a.name)
  const years = r.area.end_date && `${r.area.start_date?.slice(0, 4) ?? ''}–${r.area.end_date.slice(0, 4)}`
  const state = r.ancestors.find(a => a.kind === 'state')?.name ?? 'New Jersey'
  const where = r.area.kind === 'state' ? null : interstate(r.area.id) ? 'New York and New Jersey' : state
  const kind = KIND[r.area.kind] ?? r.area.kind.replace(/_/g, ' ')
  return [kind === r.area.name ? null : kind, up.join(', ') || (where === r.area.name ? null : where), years].filter(Boolean).join(' · ')
}

/**
 * The area's own elected officials (its jurisdiction's, or a ward's or district's), current then upcoming, as of `at`;
 * or, where it has none (the Port District), its appointed ones.
 */
const own = (r: AreaResponse, at: string) => {
  const here = r.terms.filter(t => (t.office.jurisdiction_id === r.area.id || t.seat.area_id === r.area.id) && status(t, at) !== 'past')
  return sortTerms(here.some(elected) ? here.filter(elected) : here, at)
}

/**
 * The area's own officials: the first `room` (or one fewer, to leave room for saying there are more), and how many more
 * there are. A state's are just the statewide ones. An earlier map's district's are those of its map's last day.
 */
export function ownTerms(r: AreaResponse, room: number): { shown: Term[], more: number } {
  const all = own(r, shownAt(r.area))
  const lead = r.area.kind === 'state' ? all.filter(t => t.seat.area_id === r.area.id) : all
  const shown = lead.slice(0, all.length > Math.min(room, lead.length) ? room - 1 : room)
  return { shown, more: all.length - shown.length }
}

/** Who else a card lists, district by district before statewide: a town's mayor on its wards' cards, then Congress… */
const ALSO_ORDER = [
  'mayor', 'municipal_council', 'municipal_commission',
  'us_house', 'state_senate', 'state_assembly', 'county_executive', 'county_commissioner', 'sheriff',
  'county_clerk', 'county_surrogate', 'county_register', 'governor', 'lieutenant_governor', 'us_senate',
]
const alsoRank = (t: Term) => {
  const i = ALSO_ORDER.indexOf(t.office.type)
  return i < 0 ? ALSO_ORDER.length : i
}

/**
 * What an area's card lists: its own officials, then (from `above`: the terms of every office covering or overlapping
 * it) others who represent it, but for anyone already listed. A state's: its statewide officials, then its House
 * delegation; `rest`, how many more it has (the Legislature).
 */
export function cardGroups(r: AreaResponse, above: Term[] = []): { groups: Group[], rest: number } {
  const at = shownAt(r.area)
  const mine = own(r, at)
  if (r.area.kind === 'state') {
    const statewide = mine.filter(t => t.seat.area_id === r.area.id)
    const house = mine.filter(t => t.office.type === 'us_house')
    return {
      groups: [{ terms: statewide }, ...house.length ? [{ label: 'U.S. House', terms: house }] : []],
      rest: mine.length - statewide.length - house.length,
    }
  }
  const ids = new Set(mine.map(t => t.id))
  const people = new Set(mine.map(t => t.person.id))
  const others = sortTerms(above.filter(t => elected(t) && !ids.has(t.id) && !people.has(t.person.id) && listed(t, at, today())), at)
    .sort((a, b) => alsoRank(a) - alsoRank(b))
  return {
    groups: [{ terms: mine }, ...others.length ? [{ label: `Also representing ${r.area.name}`, terms: others }] : []],
    rest: 0,
  }
}

/**
 * What a close-up colors within an area: a county's towns, a town's wards, a district's towns, the state's counties;
 * or the area's parts of `kind`.
 */
export function parts(r: AreaResponse, kind?: string): Pick<Area, 'id' | 'name'>[] {
  const kids = (k: string) => r.children.filter(c => c.kind === k && !c.end_date)
  if (kind) return kids(kind)
  if (r.area.kind === 'state') return kids('county')
  if (r.area.kind === 'county') return kids('muni').length ? kids('muni') : kids('commissioner_district')
  if (r.area.kind === 'muni') return kids('ward')
  // A district's towns, or for one of no state (the Port District), the counties it takes in all or part of.
  const of = interstate(r.area.id) ? 'county' : 'muni'
  return r.overlaps.filter(o => o.kind === of && !o.end_date)
}

/**
 * `above`: the terms of the offices covering or overlapping the area, for its "also representing". `head`: a title
 * and subtitle in place of its name and kind (the home page's, on the state's card).
 */
export function areaCard(
  r: AreaResponse,
  siblings: Area[],
  shapes: Shapes,
  o: CardOpts,
  above: Term[] = [],
  head: { title: string, subtitle: string, size?: number } = { title: r.area.name, subtitle: areaSubtitle(r) },
): string {
  const { svg, y: y0 } = heading(head.title, head.subtitle, { size: head.size })
  const panel = areaMap(r, parts(r), siblings, shapes)
  const { groups, rest } = cardGroups(r, above)
  if (!groups.some(g => g.terms.length)) {
    return frame(panel.svg + svg + text(X, y0 + 24, 'Who represents it, and since when', 24, { fill: INK }), o)
  }
  const fit = fitGroups(groups.filter(g => g.terms.length), BOTTOM - y0)
  const list = drawGroups(fit.groups, fit.size, r.area.id, shownAt(r.area), y0, o, panel.colors)
  return frame(panel.svg + svg + list, o, fit.cut + rest)
}

/** A title without the state, on a card for the state's site: "State Senator, District 33", "U.S. Senator". */
const local = (title: string) => title.replace(/New Jersey /g, '').replace(/ from New Jersey/g, '')

/** A date as a fractional year. */
const year = (d: string) => {
  const [y, m, day] = ymd(d)
  return y + (m - 1) / 12 + (day - 1) / 365
}

/** The years a term ran, as of `at`: [start, end), as fractional years; null without a start, or before it. */
function span(t: Term, at: string): [number, number] | null {
  if (!t.start_date || t.start_date > at) return null
  return [year(t.start_date), year(t.end_date && t.end_date < at ? t.end_date : at)]
}

/** One office's terms, for a lane of the timeline. */
export interface Lane { title: string, terms: Term[], current: boolean }

/** A person's terms by office, in `sortTerms` order (current, upcoming, then past, latest first). */
export function lanes(terms: Term[], at: string): Lane[] {
  const out: Lane[] = []
  for (const t of sortTerms(terms, at)) {
    const lane = out.find(l => l.terms[0].office.id === t.office.id)
    if (lane) {
      lane.terms.push(t)
      continue
    }
    // The card is New Jersey's: "State Senator, District 33", "U.S. Representative, District 6".
    const title = local(t.title)
    out.push({ title: [title, ...roleTitles(t.roles, at)].join(' · '), terms: [t], current: status(t, at) !== 'past' })
  }
  return out
}

/** A lane's terms' spans, for those with a known start. */
const spansOf = (l: Lane, at: string): [number, number][] => l.terms.flatMap(t => {
  const s = span(t, at)
  return s ? [s] : []
})

/** A timeline lane's height: as tall as the room allows, within these. */
const LANE = { min: 70, max: 96 }
/** A timeline's scale: at least this many years back, to the decade. */
const SPAN = 40

/**
 * Each office's seats, as bars on a shared axis of years ending at `at` (the same 40 years on every card, unless they've
 * served longer), with time in office and since when; `room`, the height to fill.
 */
function timeline(ls: Lane[], y0: number, room: number, at: string): { svg: string, y: number } {
  const spans = ls.flatMap(l => spansOf(l, at))
  const now = year(at)
  const from = Math.floor(Math.min(now - SPAN, ...spans.map(s => s[0])) / 10) * 10
  const x = (yr: number) => X + (yr - from) / (now - from) * TEXT_W
  // Without dates there are no bars: just the titles.
  const h = spans.length ? Math.min(LANE.max, Math.max(LANE.min, (room - 34) / ls.length)) : 36
  const big = h >= 80
  const [title, bar, note] = big ? [22, 12, 17] : [19, 8, 15]
  const out: string[] = []
  const decades = Array.from({ length: Math.floor((now - from) / 10) + 1 }, (_, i) => from + 10 * i)
  let y = y0
  for (const l of ls) {
    const [latest] = l.terms
    const first = l.terms.at(-1)!
    const soon = status(latest, at) === 'upcoming'
    const since = l.current ? latest.since : first.start_date
    const time = l.current
      ? (since && !soon ? tenure(since, at) : '')
      : since ? tenure(since, latest.end_date!) : ''
    const tw = time ? textWidth(time, title, 600) + 10 : 0
    const by = y + title + 12
    out.push(
      text(X, y + title, clip(l.title, TEXT_W - tw, title, 600), title, { fill: l.current ? INK : MUTED, weight: 600 }),
      time ? text(X + TEXT_W, y + title, time, title, { fill: l.current ? ACCENT : MUTED, weight: 600, anchor: 'end' }) : '',
    )
    if (spans.length) {
      out.push(
        `<rect x="${X}" y="${by}" width="${TEXT_W}" height="${bar}" rx="${bar / 2}" fill="${PANEL}"/>`,
        ...decades.slice(1).map(d => `<rect x="${r1(x(d) - 0.5)}" y="${by}" width="1" height="${bar}" fill="${EDGE}"/>`),
        ...spansOf(l, at).map(([a, b]) =>
          `<rect x="${r1(x(a))}" y="${by}" width="${r1(Math.max(bar, x(b) - x(a) - 2))}" height="${bar}" rx="${bar / 2}" fill="${l.current ? ACCENT : MUTED}"/>`),
      )
    }
    // The seats it went through, if more than one: "District 3 → District 6".
    const seats = l.terms.slice().reverse().map(t => t.seat.label.replace(/, \d{4} map$/, '')).filter((s, i, all) => s !== all[i - 1])
    const dates = soon ? `takes office ${fmtDate(latest.start_date!)}`
      : !since ? ''
      : l.current ? `since ${fmtDate(since)}`
      : `${fmtDate(since)} – ${fmtDate(latest.end_date!)}`
    const line = [dates, seats.length > 1 && seats.join(' → ')].filter(Boolean).join(' · ')
    if (line) out.push(text(X, by + bar + note + 8, clip(line, TEXT_W, note), note, { fill: soon ? ACCENT : MUTED }))
    y += h
  }
  if (spans.length) {
    out.push(...decades.map(d => text(x(d), y + 14, String(d), 14, { fill: MUTED, anchor: d === from ? 'start' : 'middle' })))
    y += 34
  }
  return { svg: out.join(''), y }
}

/** A web address without its scheme, "www." or a trailing slash. */
const bare = (url: string) => url.replace(/^https?:\/\/(www\.)?/, '').replace(/\/$/, '')

/** Their email, phone and web page, as published, where they fit between `y` and the bottom. */
function contactLines(c: Contact | null | undefined, y: number): string {
  if (!c) return ''
  const phone = c.locations.find(l => l.phone)?.phone
  const lines = ([['Email', c.email], ['Phone', phone], ['Web', c.web && bare(c.web)], ['Form', !c.web && c.form && bare(c.form)]] as [string, string | false | null | undefined][])
    .flatMap(([k, v]) => v ? [[k, v] as const] : [])
  const fits = Math.floor((H - 70 - y - LABEL) / 28)
  if (!lines.length || fits < 1) return ''
  const label = 'Contact'
  const out = [
    text(X, y + 20, label, 15, { fill: MUTED, weight: 600 }),
    `<line x1="${r1(X + textWidth(label, 15, 600) + 10)}" y1="${y + 15}" x2="${X + TEXT_W}" y2="${y + 15}" stroke="${EDGE}"/>`,
  ]
  lines.slice(0, fits).forEach(([k, v], i) => {
    const ly = y + LABEL + 20 + i * 28
    out.push(text(X, ly, k, 15, { fill: MUTED, weight: 600 }), text(X + 64, ly, clip(v, TEXT_W - 64, 19), 19))
  })
  return out.join('')
}

/** A person's photo, rounded, 4 wide to 5 high; or their initials. */
function portrait(id: string, name: string, x: number, y: number, w: number, photos?: Map<string, string>): string {
  const h = w * 1.25
  const photo = photos?.get(id)
  if (!photo) {
    return rect(x, y, w, h, EDGE, 12) + text(x + w / 2, y + h / 2 + w * 0.13, initials(name), w * 0.36, { fill: INK, weight: 600, anchor: 'middle' })
  }
  return `<clipPath id="portrait">${rect(x, y, w, h, PANEL, 12)}</clipPath>`
    + `<image href="${photo}" x="${x}" y="${y}" width="${w}" height="${h}" clip-path="url(#portrait)" preserveAspectRatio="xMidYMin slice"/>`
}

/** Where a person's card centers its map, and what it colors and lights there. */
export interface PersonMap {
  area: AreaResponse
  siblings: Area[]
  /** The kind of `area`'s parts to color (wards, say), else the usual. */
  kind?: string
  /** Their own districts in it, if smaller than it. */
  lit: string[]
}

const PARTY: Record<string, string> = { D: 'Democrat', R: 'Republican' }

export function personCard(p: PersonResponse, m: PersonMap, shapes: Shapes, o: CardOpts, at = today()): string {
  const terms = sortTerms(p.terms, at)
  const PHOTO = 132
  const top = 48
  const party = personParty(terms, at)
  const width = TEXT_W - PHOTO - 24
  const titles = personHeadline(terms, at)
  // Without "New Jersey" if that's what it takes to fit.
  const subtitle = [titles, local(titles)]
    .map(t => [t, party && (PARTY[party] ?? party)].filter(Boolean).join(' · '))
    .find(s => wrap(s, width, 24, 400, 2).join(' ') === s) ?? local(titles)
  const { svg, y: hy } = heading(p.person.label, subtitle, { x: X + PHOTO + 24, y: top + 44, width, size: 44 })
  const y0 = Math.max(hy, top + PHOTO * 1.25 + 32)
  const all = lanes(terms, at)
  const contact = terms.find(t => listed(t, at) && t.contact)?.contact
  // Room for the timeline, leaving some for how to reach them when it's short.
  const reach = contact ? LABEL + 3 * 28 + 8 : 0
  const shown = all.slice(0, Math.max(1, Math.floor((BOTTOM - y0 - 34) / LANE.min)))
  const room = Math.min(BOTTOM - y0, Math.max(shown.length * LANE.min + 34, BOTTOM - y0 - reach))
  const more = all.slice(shown.length).reduce((n, l) => n + l.terms.length, 0)
  const panel = areaMap(m.area, parts(m.area, m.kind), m.siblings, shapes, m.lit)
  const tl = timeline(shown, y0, room, at)
  return frame(panel.svg + portrait(p.person.id, p.person.label, X, top, PHOTO, o.photos) + svg + tl.svg + contactLines(contact, tl.y + 4), o, more)
}

/** A card for a page of the whole site's (recent changes): the state and its counties, each in a color. */
export function siteCard(title: string, subtitle: string, state: Area, counties: Area[], shapes: Shapes, o: CardOpts): string {
  const { svg } = heading(title, subtitle)
  const f = shapes.get(state.id)
  if (!f) return frame(svg, o)
  const project = projector(bounds(f), BOX)
  const drawn = counties.flatMap(a => shapes.get(a.id) ?? [])
  const colors = colorParts(drawn.map(s => ({ id: s.id, b: bounds(s) })))
  return frame([
    rect(MAP.x, MAP.y, MAP.w, MAP.h, PANEL, 14),
    ...drawn.map(s => `<path d="${pathD(s, project)}" fill="${colors.get(s.id)}" fill-opacity="0.42" stroke="${BG}" stroke-width="1.25" stroke-linejoin="round"/>`),
    `<path d="${pathD(f, project)}" fill="none" stroke="${ACCENT}" stroke-width="2" stroke-linejoin="round"/>`,
    svg,
  ].join(''), o)
}
