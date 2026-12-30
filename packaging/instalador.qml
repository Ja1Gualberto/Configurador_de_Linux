// Janela do instalador. Não executa nada: lê o estado escrito por instalador.sh e
// informa os cliques pela saída de mensagens. Argumento: caminho do arquivo de estado.
import QtQuick
import QtQuick.Controls.Fusion
import QtQuick.Layouts

ApplicationWindow {
    id: window
    property string page: "loading"
    property string heading: "Verificando o sistema…"
    property string body: ""
    property string details: ""
    property string last: ""
    readonly property string stateFile: Qt.application.arguments[Qt.application.arguments.length - 1]

    title: "Instalar Configurador de Linux"
    width: 560
    height: 440
    minimumWidth: 460
    minimumHeight: 380
    visible: true
    color: colors.window

    function send(event) { console.warn("EVENT " + event) }

    // Linhas do arquivo: página, título, texto e, nas demais, os detalhes.
    function refresh() {
        const request = new XMLHttpRequest()
        request.open("GET", "file://" + stateFile)
        request.onreadystatechange = function() {
            const text = request.responseText
            if (request.readyState !== XMLHttpRequest.DONE || !text || text === last)
                return
            last = text
            const lines = text.trim().split("\n")
            if (lines[0] === "done" && page === "installing") {
                fill.stop()
                complete.next = lines
                complete.start()
            } else {
                show(lines)
            }
        }
        request.send()
    }

    function show(lines) {
        page = lines[0]
        heading = lines[1] || ""
        body = lines[2] || ""
        details = lines.slice(3).join("\n")
        if (page === "installing") {
            bar.value = 0
            fill.start()
        } else {
            fill.stop()
        }
    }

    Component.onCompleted: send("ready")
    // Fechar no meio não interromperia o pacman; só esconderia o resultado.
    onClosing: close => close.accepted = page !== "installing" && page !== "password"

    SystemPalette { id: colors }
    Timer { interval: 200; running: true; repeat: true; onTriggered: window.refresh() }

    // A duração não é conhecida: avança cada vez mais devagar e só completa no fim.
    NumberAnimation {
        id: fill
        target: bar; property: "value"; to: 0.92; duration: 60000; easing.type: Easing.OutQuart
    }
    NumberAnimation {
        id: complete
        property var next: []
        target: bar; property: "value"; to: 1; duration: 500; easing.type: Easing.InOutCubic
        onFinished: window.show(next)
    }

    component Action: Button {
        id: action
        property bool primary: false
        Layout.preferredHeight: 36
        leftPadding: 20
        rightPadding: 20
        font.bold: primary
        contentItem: Label {
            text: action.text
            font: action.font
            color: action.primary ? colors.highlightedText : colors.buttonText
            horizontalAlignment: Text.AlignHCenter
            verticalAlignment: Text.AlignVCenter
        }
        background: Rectangle {
            radius: 6
            color: action.primary ? colors.highlight : colors.button
            opacity: action.hovered ? 0.85 : 1
            border.width: action.primary && !action.activeFocus ? 0 : 1
            border.color: action.activeFocus ? colors.windowText : colors.mid
        }
        Keys.onReturnPressed: clicked()
        Keys.onEnterPressed: clicked()
    }

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: 28
        spacing: 14

        Item { Layout.fillHeight: true; visible: !list.visible }
        Image {
            source: "logo.svg" // gravado por instalador.sh ao lado desta janela
            sourceSize: Qt.size(72, 72)
            Layout.alignment: Qt.AlignHCenter
        }
        Label {
            text: window.heading
            textFormat: Text.PlainText
            color: colors.windowText
            font.pointSize: 18
            font.bold: true
            wrapMode: Text.Wrap
            Layout.fillWidth: true
        }
        Label {
            text: window.body
            textFormat: Text.PlainText
            color: colors.windowText
            visible: text !== ""
            wrapMode: Text.Wrap
            Layout.fillWidth: true
        }
        ProgressBar {
            id: bar
            visible: window.page === "installing"
            Layout.fillWidth: true
            background: Rectangle { implicitHeight: 10; radius: 5; color: colors.base }
            contentItem: Item {
                Rectangle {
                    width: parent.width * bar.position
                    height: parent.height
                    radius: 5
                    color: colors.highlight
                }
            }
        }
        Rectangle {
            id: list
            visible: window.details !== ""
            color: colors.base
            border.color: colors.mid
            radius: 8
            Layout.fillWidth: true
            Layout.fillHeight: true
            ScrollView {
                id: scroll
                anchors.fill: parent
                anchors.margins: 12
                contentWidth: availableWidth
                Label {
                    width: scroll.availableWidth
                    text: window.details
                    textFormat: Text.PlainText
                    color: colors.text
                    wrapMode: Text.Wrap
                    lineHeight: 1.2
                }
            }
        }
        Item { Layout.fillHeight: true; visible: !list.visible }
        RowLayout {
            spacing: 10
            Item { Layout.fillWidth: true }
            Action {
                visible: ["review", "done", "error", "retry"].includes(window.page)
                text: window.page === "review" ? "Cancelar" : "Fechar"
                onClicked: Qt.quit()
            }
            Action {
                visible: ["review", "done", "retry"].includes(window.page)
                primary: true
                focus: true
                text: ({ review: "Instalar", done: "Abrir", retry: "Abrir terminal" })[window.page] || ""
                onVisibleChanged: if (visible) forceActiveFocus()
                onClicked: window.send(window.page)
            }
        }
    }
}
