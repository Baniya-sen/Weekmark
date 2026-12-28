export const ALLOWED_AVATAR_TYPES = ["image/jpeg", "image/png", "image/webp"];
export const MAX_AVATAR_BYTES = 5 * 1024 * 1024; // 5 MB
export const MAX_PREVIEW_BYTES = 200 * 1024; // 200 KB

function loadImage(file) {
  return new Promise((resolve, reject) => {
    const objectUrl = URL.createObjectURL(file);
    const img = new Image();
    img.onload = () => {
      URL.revokeObjectURL(objectUrl);
      resolve(img);
    };
    img.onerror = () => {
      URL.revokeObjectURL(objectUrl);
      reject(new Error("Could not read image file."));
    };
    img.src = objectUrl;
  });
}

function canvasToWebpBlob(canvas, quality) {
  return new Promise((resolve, reject) => {
    canvas.toBlob(
      (blob) => {
        if (blob) resolve(blob);
        else reject(new Error("Could not generate image preview."));
      },
      "image/webp",
      quality
    );
  });
}

/**
 * Center-crops and resizes an image File to a square WebP preview Blob (<= 200 KB).
 */
export async function createAvatarPreview(file, size = 256) {
  const img = await loadImage(file);
  const canvas = document.createElement("canvas");
  canvas.width = size;
  canvas.height = size;

  const ctx = canvas.getContext("2d");
  if (!ctx) throw new Error("Browser canvas is unavailable.");

  const side = Math.min(img.naturalWidth, img.naturalHeight);
  const sx = (img.naturalWidth - side) / 2;
  const sy = (img.naturalHeight - side) / 2;

  ctx.drawImage(img, sx, sy, side, side, 0, 0, size, size);

  let blob = await canvasToWebpBlob(canvas, 0.82);
  if (blob.size > MAX_PREVIEW_BYTES) {
    blob = await canvasToWebpBlob(canvas, 0.62);
  }
  if (blob.size > MAX_PREVIEW_BYTES) {
    throw new Error("Preview image is still larger than 200 KB. Try a smaller photo.");
  }
  return blob;
}
