import { expect, test } from 'vitest'
import { around, projector, type Bounds } from './shapes'

const BOX = { x: 10, y: 10, w: 400, h: 400 }
// On the equator, so a degree is the same size both ways.
const FRAME: Bounds = [0, -8, 8, 8]
const round = (b: Bounds) => b.map(n => Math.round(n * 100) / 100)

test('around: the focus takes up its share of the box, centred where the frame allows', () => {
  expect(round(around([4, -0.5, 5, 0.5], FRAME, 0.25, BOX))).toEqual([2.5, -2, 6.5, 2])
  // In a corner: kept within the frame. (Degrees of longitude are a little shorter up there, so it's a little wider.)
  expect(round(around([7, 7, 8, 8], FRAME, 0.25, BOX))).toEqual([3.97, 4, 8, 8])
})

test('around: a window wider than the frame is centred on it', () => {
  const [x0, , x1] = around([0, -1.5, 3, 1.5], FRAME, 0.25, BOX)
  expect([x0, x1].map(n => Math.round(n * 100) / 100)).toEqual([-2, 10])
})

test('around: all of the frame, if the focus is already big enough', () => {
  expect(around([0, -4, 8, 4], FRAME, 0.25, BOX)).toEqual(FRAME)
})

test('projector: fits the bounds in the box, north up', () => {
  const project = projector([0, -4, 8, 4], BOX)
  expect([project([0, 4]), project([8, -4])].map(p => p.map(Math.round))).toEqual([[10, 10], [410, 410]])
})
