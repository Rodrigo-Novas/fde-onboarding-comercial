// Ejecutar swift scripts/informe_pe5.swift desde la raíz del proyecto en macOS.
import AppKit
import Foundation

typealias Objeto = [String:Any]
let datos = try Data(contentsOf:URL(fileURLWithPath:"evidencia/pe5.json"))
let informe = try JSONSerialization.jsonObject(with:datos) as! Objeto
let repo = "https://github.com/Rodrigo-Novas/fde-onboarding-comercial"
var papel = CGRect(x:0,y:0,width:595,height:842)
let tinta = NSColor(calibratedRed:0.11,green:0.17,blue:0.21,alpha:1)
let verde = NSColor(calibratedRed:0.02,green:0.34,blue:0.30,alpha:1)
let claro = NSColor(calibratedRed:0.92,green:0.96,blue:0.95,alpha:1)
let gris = NSColor(calibratedWhite:0.34,alpha:1)
let linea = NSColor(calibratedWhite:0.82,alpha:1)
let margen: CGFloat = 40
func obj(_ o:Objeto,_ k:String)->Objeto { o[k] as! Objeto }
func s(_ o:Objeto,_ k:String)->String { o[k] as! String }
func json(_ o:Any)->String { String(decoding:try! JSONSerialization.data(withJSONObject:o, options:[.sortedKeys,.withoutEscapingSlashes]),as:UTF8.self) }
func caja(_ x:CGFloat,_ y:CGFloat,_ w:CGFloat,_ h:CGFloat)->CGRect { CGRect(x:x,y:842-y-h,width:w,height:h) }

final class Documento {
    let ruta:URL, temp:URL, pdf:CGContext
    init(_ nombre:String) {
        ruta=URL(fileURLWithPath:"rfc-prd/"+nombre)
        temp=ruta.deletingLastPathComponent().appendingPathComponent(UUID().uuidString+".tmp")
        pdf=CGContext(temp as CFURL,mediaBox:&papel,[kCGPDFContextAuthor:"Rodrigo Novas",kCGPDFContextTitle:"Integración del CRM y canal de WhatsApp"] as CFDictionary)!
    }
    func guardar() throws {
        pdf.closePDF()
        if FileManager.default.fileExists(atPath:ruta.path) { _=try FileManager.default.replaceItemAt(ruta,withItemAt:temp) }
        else { try FileManager.default.moveItem(at:temp,to:ruta) }
        print(ruta.path)
    }
    func rect(_ x:CGFloat,_ y:CGFloat,_ w:CGFloat,_ h:CGFloat,_ color:NSColor) {
        pdf.setFillColor(color.cgColor); pdf.fill(caja(x,y,w,h))
    }
    @discardableResult func txt(_ str:String,_ x:CGFloat,_ y:CGFloat,_ w:CGFloat,_ size:CGFloat=11,_ weight:NSFont.Weight = .regular,_ color:NSColor=tinta,mono:Bool=false)->CGFloat {
        let estilo=NSMutableParagraphStyle(); estilo.lineSpacing=2
        let font=mono ? NSFont.monospacedSystemFont(ofSize:size,weight:weight) : NSFont.systemFont(ofSize:size,weight:weight)
        let cadena=NSAttributedString(string:str,attributes:[.font:font,.foregroundColor:color,.paragraphStyle:estilo])
        let opt:NSString.DrawingOptions=[.usesLineFragmentOrigin,.usesFontLeading]
        let h=ceil(cadena.boundingRect(with:CGSize(width:w,height:1600),options:opt).height)+2
        cadena.draw(with:caja(x,y,w,h+5),options:opt)
        return y+h
    }
    func titulo(_ str:String,_ y:CGFloat)->CGFloat { txt(str,40,y,515,15.5,.semibold,verde)+5 }
    func parrafo(_ str:String,_ y:CGFloat)->CGFloat { txt(str,40,y,515,11)+8 }
    func pagina(_ titulo:String,_ bajada:String,_ pagina:Int,_ total:Int) {
        pdf.beginPDFPage(nil); NSGraphicsContext.current=NSGraphicsContext(cgContext:pdf,flipped:false)
        let destino=pagina==1 ? repo : "RODRIGO NOVAS   /   ONBOARDING COMERCIAL"
        txt(destino,40,25,515,10,.medium,verde)
        if pagina==1 { pdf.setURL(URL(string:repo)! as CFURL,for:caja(40,25,370,16)) }
        txt(titulo,40,49,515,25,.bold)
        txt(bajada,40,87,515,11,.regular,gris)
        rect(40,798,515,0.6,linea)
        txt("FDE   /   Preentrega 5     ·     Rodrigo Novas",40,807,430,9,.regular,gris)
        txt("\(pagina) / \(total)",520,807,40,9,.regular,gris)
    }
    func cerrar(_ y:CGFloat) { precondition(y<790,"Contenido fuera de página: \(y)"); pdf.endPDFPage() }
    func flecha(_ puntos:[(CGFloat,CGFloat)]) {
        let ps=puntos.map { CGPoint(x:$0.0,y:842-$0.1) }
        pdf.setStrokeColor(verde.cgColor);pdf.setLineWidth(1.3);pdf.beginPath()
        pdf.move(to:ps.first!);for q in ps.dropFirst(){pdf.addLine(to:q)};pdf.strokePath()
        let p=ps[ps.count-2], q=ps.last!, a=atan2(q.y-p.y,q.x-p.x)
        pdf.setFillColor(verde.cgColor);pdf.beginPath();pdf.move(to:q)
        for d in [-0.5,0.5] {pdf.addLine(to:CGPoint(x:q.x-7*cos(a+d),y:q.y-7*sin(a+d)))}
        pdf.closePath();pdf.fillPath()
    }
    func nodo(_ nombre:String,_ x:CGFloat,_ y:CGFloat,_ w:CGFloat) {
        rect(x,y,w,26,claro);txt(nombre,x+7,y+5,w-11,10,.semibold,verde)
    }
}
let d=Documento("FDE_PE5_Novas_Rodrigo.pdf")
let crudo=obj(informe,"sucio"), limpio=obj(informe,"limpio")
let resultados=s(informe,"pytest").components(separatedBy:"\n")
let total=resultados.last(where:{$0.contains(" passed in ")})!.trimmingCharacters(in:CharacterSet(charactersIn:"= "))
func celda(_ valor:Any)->String {
    if let dato=valor as? String {return "«"+dato+"»"}
    return valor is NSNull ? "null" : String(describing:valor)
}
d.pagina("Integración con el CRM del cliente","Preentrega 5   /   Adaptación de datos y validación de la integración",1,3)
var y=d.parrafo("Conecté el agente comercial a una API que reproduce un CRM Salesforce con una exportación histórica. El adaptador transforma los datos antes de entregarlos a las herramientas MCP de lectura y seguimiento. El supervisor de PE4 sigue aprobando cada escritura.",120)
y=d.titulo("Una oportunidad antes y después de Pydantic",y+4)
let pares=[("OPP_ID","id"),("ACCOUNT","cliente"),("NEXT_STEP","seguimiento"),("REV","version"),("FECHA","fecha"),("IMPORTE","monto"),("ETAPA","etapa"),("CONTACTO","contacto")]
d.rect(40,y,515,22,verde);d.txt("Campo legacy / dominio",48,y+4,190,9.5,.bold,.white);d.txt("Respuesta del CRM",230,y+4,158,9.5,.bold,.white);d.txt("Modelo validado",410,y+4,138,9.5,.bold,.white);y+=22
for (i,p) in pares.enumerated() {
    if i%2==0 {d.rect(40,y,515,23,claro)}
    d.txt(p.0+" → "+p.1,48,y+4,178,9.5,.medium)
    d.txt(celda(crudo[p.0]!),230,y+4,175,9.2,.regular,tinta,mono:true)
    d.txt(celda(limpio[p.1]!),410,y+4,141,9.2,.regular,tinta,mono:true)
    y+=23
}
y=d.parrafo("Las fechas admiten DD/MM/AAAA y AAAA-MM-DD. El importe se interpreta como decimal exacto con formato regional. La salida JSON conserva los centavos como texto. Los marcadores de ausencia se convierten en null. Un importe ambiguo genera un error de validación.",y+9)
y=d.titulo("Pruebas ejecutadas con pytest",y+4)
y=d.txt("$ python -m pytest -v pruebas/test_integracion_pe5.py",40,y,515,9.6,.medium,verde,mono:true)+7
let seleccion=["test_firma_invalida","test_evento_vencido","test_evento_repetido_concurrente_pasa_una_vez_por_el_agente","test_normalizacion_dato_sucio[monto]","test_scope_lectura_no_escribe","test_sistema_caido_el_agente_responde","test_reinicio_del_envio_no_duplica_agente_ni_mensaje"]
for nombre in seleccion {
    let salida=resultados.first(where:{$0.contains("::"+nombre+" PASSED")})!
    let caso=salida.components(separatedBy:"::").last!.components(separatedBy:" PASSED").first!
    y=d.txt(caso+"   PASSED",40,y,515,8.8,.regular,tinta,mono:true)+1
}
y=d.txt(total,40,y+3,515,11,.bold,verde)+8
y=d.parrafo("Al agotarse los intentos de conexión, el agente cerró el hilo con este mensaje.",y)
y=d.txt("«"+s(informe,"caida")+"»",40,y,515,11,.medium)+4
d.cerrar(y)

d.pagina("Del webhook a la respuesta","Mensaje entrante de WhatsApp Business y receptor de prueba",2,3)
let mensaje=obj(informe,"mensaje"), entrada=(mensaje["entry"] as! [Objeto])[0], cambio=(entrada["changes"] as! [Objeto])[0], valor=obj(cambio,"value")
let m=(valor["messages"] as! [Objeto])[0], meta=obj(valor,"metadata")
y=d.titulo("Mensaje enviado al webhook",124)
y=d.parrafo("Firmé los bytes del cuerpo con HMAC-SHA256. El mensaje de texto ingresó por POST /webhook con la estructura de notificación de WhatsApp Cloud API. Los números y los identificadores son ficticios.",y)
let bloque=[
    "object = "+s(mensaje,"object")+"   |   entry.id = "+s(entrada,"id"),
    "changes.field = "+s(cambio,"field")+"   |   messaging_product = "+s(valor,"messaging_product"),
    "metadata.phone_number_id = "+s(meta,"phone_number_id"),
    "messages[0] = "+json(m)
].joined(separator:"\n")
d.rect(40,y,515,92,claro)
d.txt(bloque,48,y+7,499,9.2,.regular,tinta,mono:true)
y+=102
y=d.titulo("Acuse, deduplicación y ejecución",y)
let seg=obj(informe,"agente"),envio=obj(informe,"envio")
y=d.parrafo("El primer POST confirmó HTTP 200 en \(informe["ack_ms"]!) ms en esta corrida. El acuse se emitió después de guardar el evento en SQLite. El trabajador procesó la consulta por separado.",y)
y=d.txt("Primera entrega   "+json(informe["ack"]!)+"\nSegunda entrega   "+json(informe["duplicado"]!),40,y,515,10,.medium,tinta,mono:true)+10
y=d.parrafo("El directorio de desarrollo vinculó el remitente con bd-demo, rol Sales. El agente ejecutó consultar_oportunidad a través de MCP. El adaptador pidió un token con scope lectura y consultó OP-1043. La cola guardó la respuesta antes de enviarla al receptor.",y)
y=d.txt("«"+s(envio,"body")+"»",40,y+2,515,14,.semibold,verde)+5
y=d.txt("Destino "+s(envio,"to")+"   ·   evento "+s(envio,"event_id")+"   ·   un envío confirmado",40,y,515,9.3,.medium,gris)+13
y=d.titulo("Qué garantiza la cola",y)
y=d.parrafo("messages[].id es único. Si se vuelve a entregar el webhook, el evento conserva su hilo. Si el receptor guardó el mensaje pero se perdió el acuse, el trabajador reintenta con la misma clave y recupera la entrega previa. El test de reinicio verifica que el agente y el receptor produzcan una sola respuesta observable.",y)
y=d.parrafo("La prueba se ejecutó con "+s(informe,"transporte")+". El agente y el servidor MCP corrieron en procesos separados. El destino fue el receptor de desarrollo.",y)
let urlMeta="https://www.postman.com/meta/whatsapp-business-platform/documentation/wlk6lh4/whatsapp-cloud-api"
d.txt("Referencia de formato · Colección oficial de Meta, WhatsApp Cloud API",40,y,515,9,.medium,verde)
d.pdf.setURL(URL(string:urlMeta)! as CFURL,for:caja(40,y,430,15))
y=d.titulo("Identidad del comercial · diseño de SSO",y+22)
let z=y
d.nodo("Comercial",40,z,101); d.nodo("IdP OIDC",177,z,111); d.nodo("Aplicación",324,z,112); d.nodo("Agente",468,z,87)
d.flecha([(141,z+13),(177,z+13)]); d.flecha([(288,z+13),(324,z+13)]); d.flecha([(436,z+13),(468,z+13)])
y=d.parrafo("El comercial inicia sesión con OIDC y código con PKCE. La aplicación verifica firma, emisor, audiencia, caducidad y nonce. Vincula el número verificado con el usuario y su rol del directorio. El agente recibe esa identidad para filtrar documentos y atribuir aprobaciones.",z+32)
d.cerrar(y)

d.pagina("Integración y decisiones","Endpoints del piloto, permisos y recuperación ante fallos",3,3)
y=d.titulo("Tabla de integración",119)
let xs:[CGFloat]=[40,172,279,406], anchos:[CGFloat]=[132,107,127,149]
func fila(_ ss:[String],_ h:CGFloat,_ header:Bool=false,_ par:Bool=false) {
    if header || par {d.rect(40,y,515,h,header ? verde : claro)}
    for i in ss.indices { d.txt(ss[i],xs[i]+4,y+4,anchos[i]-8,header ? 9.5 : 9.25,header ? .bold : .regular,header ? .white : tinta) }
    d.rect(40,y+h,515,0.5,linea);y+=h
}
fila(["Endpoint","Autenticación","Límite aplicado","Si falla"],22,true)
fila(["POST /token","Basic · cliente + secreto","Un scope por cliente. Token válido por 300 s","El adaptador acota los intentos y comunica la caída."],50,false,true)
fila(["GET /legacy/\noportunidades/{id}","Bearer · lectura","Una oportunidad por ID","Hasta 3 intentos ante error transitorio."],44)
fila(["PUT …/{id}/seguimiento","Bearer · escritura","5–300 caracteres, versión y aprobación","Reutiliza la operación. Un conflicto exige revisión."],48,false,true)
fila(["POST /webhook","HMAC del cuerpo","64 KiB. Ventana de 300 s","HTTP 401 por firma inválida o evento vencido."],48)
fila(["POST /prueba/{tel}/\nmessages","Bearer del canal","Una salida por evento","3 intentos. Si se agotan, queda registrado el fallo."],46,false,true)
y=d.titulo("Decisiones y trade-offs",y+16)
y=d.parrafo("Elegí Salesforce porque el proceso de onboarding ya ubica allí la oportunidad, la reunión y el próximo seguimiento. La simulación cubre la operación que necesita el comercial después de la reunión. El adaptador interpreta las fechas y los importes de la exportación histórica en un solo lugar. Así puedo cambiar el origen de los datos y seguir usando la propuesta que el supervisor revisa en PE4.",y)
y=d.parrafo("El tiempo que tarda el agente depende del CRM y de las herramientas que seleccione. Durante esa espera, el proveedor del canal podría repetir un webhook. Por eso confirmo la recepción en cuanto SQLite guarda el evento. El trabajador conserva la respuesta antes de enviarla y reutiliza el identificador del mensaje si pierde el acuse. El costo es que el usuario espera un segundo paso para recibir su respuesta. Un solo trabajador simplifica el piloto y limita cuántas consultas se atienden al mismo tiempo.",y)
y=d.parrafo("La identidad humana y la del proceso responden a preguntas distintas. El rol del comercial indica qué documentos puede consultar y a quién atribuir una aprobación. El cliente OAuth del MCP determina qué operación acepta el CRM. Incluso con permiso de escritura, el agente debe presentar el texto, la oportunidad y la versión que aprobó el supervisor.",y)
y=d.parrafo("Negué al agente la eliminación de oportunidades y la modificación de permisos. Para registrar el próximo paso alcanza con actualizar el seguimiento. Si otra persona ya editó la oportunidad, la versión deja de coincidir y el cambio vuelve a revisión. Si el CRM está caído, el agente informa que no pudo confirmar la operación.",y)
d.cerrar(y);try d.guardar()
