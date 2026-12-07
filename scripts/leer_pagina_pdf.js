// Ejecutado por osascript (JavaScript for Automation) en macOS.
ObjC.import("PDFKit");
function run(argv) {
    const doc = $.PDFDocument.alloc.initWithURL($.NSURL.fileURLWithPath(argv[0]));
    const pagina = Number(argv[1]);
    if (pagina < 1 || pagina > doc.pageCount) throw Error("Página del manifiesto fuera de rango");
    return ObjC.unwrap(doc.pageAtIndex(pagina - 1).string);
}
