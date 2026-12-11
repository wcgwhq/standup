/**
 * The room's meshes as the GPU takes them, from the file scripts/room/meshfile.py packs: two counts
 * (corners, indices), 28 bytes a corner, then the triangles. That file says how they are packed.
 */
const CORNER = 28;
const FINE = 100000;

/** Let the page draw a frame: there are a million corners to go through. */
const breathe = () => new Promise((done) => setTimeout(done));

export async function unpackMeshes(data: ArrayBuffer): Promise<ArrayBuffer> {
  const [corners, indices] = new Uint32Array(data, 0, 2);
  const packed = new Uint8Array(data);
  const plain = new ArrayBuffer(8 + corners * CORNER + indices * 4);
  new Uint32Array(plain, 0, 2).set([corners, indices]);
  const [floats, bytes, shorts] = [
    new Float32Array(plain, 8),
    new Int8Array(plain, 8),
    new Uint16Array(plain, 8),
  ];
  let at = 8;

  // Each of a corner's numbers: where it goes, how many bytes it takes, and what a step of it is worth.
  const numbers: [Float32Array | Int8Array | Uint16Array, number, number, number][] = [
    ...[0, 1, 2, 4, 5].map((slot) => [floats, slot, 4, FINE] as [Float32Array, number, number, number]),
    ...[12, 13, 14].map((slot) => [bytes, slot, 1, 1] as [Int8Array, number, number, number]),
    ...[12, 13].map((slot) => [shorts, slot, 2, 1] as [Uint16Array, number, number, number]),
  ];
  for (const [into, slot, width, fine] of numbers) {
    const stride = CORNER / into.BYTES_PER_ELEMENT;
    let last = 0;
    for (let i = 0; i < corners; i++) {
      let step = 0;
      for (let k = 0; k < width; k++) step |= packed[at + k * corners + i] << (8 * k);
      last += (step >>> 1) ^ -(step & 1);
      into[slot + i * stride] = last / fine;
    }
    at += corners * width;
    await breathe();
  }

  const triangles = new Uint32Array(plain, 8 + corners * CORNER);
  let newest = 0;
  for (let i = 0; i < indices; i++) {
    const back =
      packed[at + i] |
      (packed[at + indices + i] << 8) |
      (packed[at + 2 * indices + i] << 16) |
      (packed[at + 3 * indices + i] << 24);
    triangles[i] = newest - back;
    if (!back) newest++;
  }
  return plain;
}
