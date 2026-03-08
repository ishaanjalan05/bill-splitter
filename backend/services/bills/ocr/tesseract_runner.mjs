import Tesseract from "tesseract.js";

async function main() {
  const imagePath = process.argv[2];
  const lang = process.argv[3] || "eng";

  if (!imagePath) {
    console.error("Missing image path argument.");
    process.exit(1);
  }

  try {
    const result = await Tesseract.recognize(imagePath, lang);
    const text = result?.data?.text ?? "";
    process.stdout.write(JSON.stringify({ text: text.trim() }));
  } catch (error) {
    const message = error instanceof Error ? error.message : String(error);
    console.error(message);
    process.exit(1);
  }
}

main();
