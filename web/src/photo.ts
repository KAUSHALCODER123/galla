const LONGEST_SIDE = 2000; // enough to read small print, light enough for a weak network

/** A phone photo as a smaller, upright JPEG. PDFs, and photos the browser can't open, stay as they are. */
export async function shrink(file: Blob): Promise<Blob> {
  if (!file.type.startsWith("image/")) return file;
  const photo = await createImageBitmap(file).catch(() => null);
  if (!photo) return file;
  const scale = Math.min(1, LONGEST_SIDE / Math.max(photo.width, photo.height));
  if (scale === 1 && file.type === "image/jpeg" && file.size < 1_500_000) return file;
  const canvas = document.createElement("canvas");
  canvas.width = Math.round(photo.width * scale);
  canvas.height = Math.round(photo.height * scale);
  canvas.getContext("2d")?.drawImage(photo, 0, 0, canvas.width, canvas.height);
  return new Promise((resolve) => canvas.toBlob((small) => resolve(small ?? file), "image/jpeg", 0.85));
}
