import Network
import UIKit
import WebKit

/// Casca do app: mostra a página que vem dentro do app e faz só a conexão TCP com o ventilador.
@main
final class Aplicativo: UIResponder, UIApplicationDelegate {
    func application(_ application: UIApplication, configurationForConnecting sessao: UISceneSession,
                     options: UIScene.ConnectionOptions) -> UISceneConfiguration {
        let c = UISceneConfiguration(name: nil, sessionRole: sessao.role)
        c.delegateClass = Cena.self
        return c
    }
}

final class Cena: UIResponder, UIWindowSceneDelegate {
    var window: UIWindow?

    func scene(_ scene: UIScene, willConnectTo sessao: UISceneSession, options: UIScene.ConnectionOptions) {
        guard let cena = scene as? UIWindowScene else { return }
        let janela = UIWindow(windowScene: cena)
        janela.overrideUserInterfaceStyle = .dark
        janela.rootViewController = Tela()
        janela.makeKeyAndVisible()
        window = janela
    }
}

final class Tela: UIViewController, WKScriptMessageHandler, WKNavigationDelegate {
    private var web: WKWebView!
    private let canais = Canais()

    override var preferredStatusBarStyle: UIStatusBarStyle { .lightContent }

    override func viewDidLoad() {
        super.viewDidLoad()
        let fundo = UIColor(red: 0x14 / 255, green: 0x16 / 255, blue: 0x1B / 255, alpha: 1)
        let c = WKWebViewConfiguration()
        c.setURLSchemeHandler(Pagina(), forURLScheme: "ventilador")
        c.userContentController.add(self, name: "ponte")
        c.allowsInlineMediaPlayback = true
        c.mediaTypesRequiringUserActionForPlayback = []
        web = WKWebView(frame: view.bounds, configuration: c)
        web.autoresizingMask = [.flexibleWidth, .flexibleHeight]
        web.navigationDelegate = self
        web.isOpaque = false
        web.backgroundColor = fundo
        web.scrollView.backgroundColor = fundo
        web.scrollView.contentInsetAdjustmentBehavior = .never
        web.scrollView.isScrollEnabled = false
        view.backgroundColor = fundo
        view.addSubview(web)
        web.load(URLRequest(url: URL(string: "ventilador://app/index.html")!))
    }

    func webView(_ webView: WKWebView, decidePolicyFor acao: WKNavigationAction,
                 decisionHandler: @escaping (WKNavigationActionPolicy) -> Void) {
        decisionHandler(acao.request.url?.scheme == "ventilador" ? .allow : .cancel)
    }

    /// Se o iPhone encerrar a página por falta de memória, abre de novo em vez de deixar a tela vazia.
    func webViewWebContentProcessDidTerminate(_ webView: WKWebView) {
        UIApplication.shared.isIdleTimerDisabled = false
        webView.reload()
    }

    func userContentController(_ controle: WKUserContentController, didReceive mensagem: WKScriptMessage) {
        guard let p = mensagem.body as? [String: Any], let pedido = p["pedido"] as? Int, let metodo = p["metodo"] as? String else { return }
        if metodo == "acordado" {
            UIApplication.shared.isIdleTimerDisabled = p["sim"] as? Bool ?? false
            responder(pedido, true, "\"\"")
            return
        }
        canais.atender(metodo, p) { [weak self] resultado in
            DispatchQueue.main.async {
                switch resultado {
                case .success(let valor): self?.responder(pedido, true, valor)
                case .failure: self?.responder(pedido, false, "\"falhou\"")
                }
            }
        }
    }

    /// valor já vem em JSON: um número ou base64 entre aspas
    private func responder(_ pedido: Int, _ ok: Bool, _ valor: String) {
        web.evaluateJavaScript("respostaPonte(\(pedido),\(ok),\(valor))", completionHandler: nil)
    }
}

/// Entrega os arquivos que vieram dentro do app.
final class Pagina: NSObject, WKURLSchemeHandler {
    func webView(_ webView: WKWebView, start tarefa: WKURLSchemeTask) {
        let nome = tarefa.request.url?.lastPathComponent ?? ""
        let tipos = ["html": "text/html", "js": "text/javascript", "css": "text/css"]
        guard let url = tarefa.request.url, let arquivo = Bundle.main.url(forResource: nome, withExtension: nil, subdirectory: "www"),
              let dados = try? Data(contentsOf: arquivo) else {
            tarefa.didFailWithError(URLError(.fileDoesNotExist))
            return
        }
        let tipo = tipos[arquivo.pathExtension] ?? "application/octet-stream"
        tarefa.didReceive(HTTPURLResponse(url: url, statusCode: 200, httpVersion: "HTTP/1.1", headerFields: [
            "Content-Type": tipo + "; charset=utf-8", "Content-Length": String(dados.count),
        ])!)
        tarefa.didReceive(dados)
        tarefa.didFinish()
    }

    func webView(_ webView: WKWebView, stop tarefa: WKURLSchemeTask) {}
}

/// Conexões com o ventilador, sempre pelo WiFi (o iPhone mandaria pelo 4G, porque essa rede não tem internet).
final class Canais {
    typealias Fim = (Result<String, Error>) -> Void
    private struct Falha: Error {}

    private final class Canal {
        let conexao: NWConnection
        var chegou = Data()
        var fechado = false
        var esperando: ((Bool) -> Void)?
        init(_ c: NWConnection) { conexao = c }
    }

    private let fila = DispatchQueue(label: "ventilador")       // tudo acontece aqui, um passo por vez
    private var canais: [Int: Canal] = [:]
    private var numero = 0

    func atender(_ metodo: String, _ p: [String: Any], _ fim: @escaping Fim) {
        fila.async {
            if metodo == "conectar" { return self.conectar(p["porta"] as? Int ?? 0, fim) }
            guard let id = p["id"] as? Int, let canal = self.canais[id] else { return fim(.failure(Falha())) }
            switch metodo {
            case "enviar":
                guard let dados = Data(base64Encoded: p["dados"] as? String ?? "") else { return fim(.failure(Falha())) }
                canal.conexao.send(content: dados, completion: .contentProcessed { erro in
                    fim(erro == nil ? .success("\"\"") : .failure(Falha()))
                })
            case "receber":
                self.receber(canal, p["ms"] as? Int ?? 1000, fim)
            case "fechar":
                self.canais[id] = nil
                canal.conexao.cancel()
                fim(.success("\"\""))
            default:
                fim(.failure(Falha()))
            }
        }
    }

    private func conectar(_ porta: Int, _ fim: @escaping Fim) {
        guard porta == 5233 || porta == 5499 else { return fim(.failure(Falha())) }
        let tcp = NWProtocolTCP.Options()
        tcp.noDelay = true
        let op = NWParameters(tls: nil, tcp: tcp)
        op.requiredInterfaceType = .wifi
        let c = NWConnection(host: "192.168.4.1", port: NWEndpoint.Port(rawValue: UInt16(porta))!, using: op)
        let canal = Canal(c)
        numero += 1
        let id = numero
        var respondeu = false
        func terminar(_ ok: Bool) {
            guard !respondeu else { return }
            respondeu = true
            if ok {
                canais[id] = canal
                ouvir(canal)
                fim(.success(String(id)))
            } else {
                c.cancel()
                fim(.failure(Falha()))
            }
        }
        c.stateUpdateHandler = { estado in
            switch estado {
            case .ready: terminar(true)
            case .failed, .cancelled:
                terminar(false)
                canal.fechado = true
                canal.esperando?(true)
            default: break
            }
        }
        c.start(queue: fila)
        fila.asyncAfter(deadline: .now() + 4) { terminar(false) }
    }

    private func ouvir(_ canal: Canal) {
        canal.conexao.receive(minimumIncompleteLength: 1, maximumLength: 8192) { [weak self] dados, _, acabou, erro in
            if let dados = dados { canal.chegou.append(dados) }
            if acabou || erro != nil { canal.fechado = true }
            canal.esperando?(true)
            if !canal.fechado { self?.ouvir(canal) }
        }
    }

    private func receber(_ canal: Canal, _ ms: Int, _ fim: @escaping Fim) {
        func entregar() {
            if !canal.chegou.isEmpty {
                let dados = canal.chegou
                canal.chegou = Data()
                fim(.success("\"" + dados.base64EncodedString() + "\""))
            } else if canal.fechado {
                fim(.failure(Falha()))
            } else {
                fim(.success("\"\""))
            }
        }
        if !canal.chegou.isEmpty || canal.fechado { return entregar() }
        var feito = false
        canal.esperando = { _ in
            guard !feito else { return }
            feito = true
            canal.esperando = nil
            entregar()
        }
        let meu = canal.esperando
        fila.asyncAfter(deadline: .now() + .milliseconds(ms)) { if !feito { meu?(false) } }
    }
}
