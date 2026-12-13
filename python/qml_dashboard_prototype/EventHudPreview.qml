import QtQuick

// Display fixtures only. This item has no backend or device bindings.
Item {
    id: view
    required property var options
    property bool english: false
    property real remaining: 0
    readonly property bool active: remaining > 0
    readonly property real factor: Math.min(options.scale / 100, (width - 32) / 520)
    readonly property real centerFactor: Math.max(.85, Math.min(1.25, factor))
    readonly property color pink: "#ff459f"
    readonly property color violet: "#c9a8ff"
    readonly property color alert: "#ff4d61"
    readonly property color panel: Qt.rgba(.08, .025, .08, options.opacity / 100)
    implicitWidth: 780
    implicitHeight: 360

    function tr(zh, en) { return english ? en : zh }
    function play() { countdown.restart() }
    function stop() { countdown.stop(); remaining = 0 }
    NumberAnimation {
        id: countdown
        target: view; property: "remaining"; from: 3; to: 0; duration: 3000
    }

    Rectangle {
        anchors.fill: parent
        radius: 10
        gradient: Gradient {
            GradientStop { position: 0; color: "#211b30" }
            GradientStop { position: 1; color: "#342139" }
        }
    }
    component Rule: Rectangle {
        height: 1
        width: parent.width
        color: "#f04c9e"
        opacity: .65
    }
    component EventCell: Item {
        id: cell
        required property string title
        required property string value
        required property string detail
        required property color accent
        required property real ratio
        Rectangle { width: 2; height: parent.height; color: parent.accent }
        Text {
            anchors.left: parent.left; anchors.leftMargin: parent.width * .045
            width: parent.width * .495; height: parent.height * .46
            text: parent.title; color: parent.accent; font.pixelSize: 13 * view.factor
            font.bold: true; fontSizeMode: Text.Fit; minimumPixelSize: 7
            verticalAlignment: Text.AlignVCenter
        }
        Text {
            anchors.right: parent.right; anchors.rightMargin: parent.width * .04
            width: parent.width * .42; height: parent.height * .46
            text: parent.value; color: "#fff4fe"; font.pixelSize: 16 * view.factor
            font.bold: true; fontSizeMode: Text.Fit; minimumPixelSize: 7
            horizontalAlignment: Text.AlignRight; verticalAlignment: Text.AlignVCenter
        }
        Text {
            x: parent.width * .045; y: parent.height * .46
            width: parent.width * .915; height: parent.height * .41
            text: parent.detail; color: "#efe0fa"; font.pixelSize: 12 * view.factor
            fontSizeMode: Text.Fit; minimumPixelSize: 7; verticalAlignment: Text.AlignVCenter
        }
        Rectangle {
            x: parent.width * .045; y: parent.height * .913
            width: parent.width * .915; height: parent.height * .052
            color: Qt.alpha(parent.accent, .19)
            Rectangle { height: parent.height; width: parent.width * cell.ratio; color: cell.accent }
        }
    }

    Column {
        anchors.horizontalCenter: parent.horizontalCenter
        anchors.bottom: parent.bottom; anchors.bottomMargin: 14
        spacing: 5 * view.factor
        width: Math.min(view.width - 28, Math.max(396, wave.count * 174) * view.factor)
        Rectangle {
            width: parent.width; height: 62 * view.factor; color: view.panel
            Rule {}
            Rule { anchors.bottom: parent.bottom; color: "#d9b4e6"; opacity: .3 }
            Row {
                anchors.fill: parent; anchors.margins: 5 * view.factor; spacing: 10 * view.factor
                EventCell {
                    width: (parent.width - parent.spacing) / 2; height: parent.height
                    title: view.tr("不刷RP就会死", "RP rate")
                    value: "0.00 RP/s"
                    detail: view.active ? view.tr("计时暂停", "Timer paused")
                            : view.tr("阈值 0.10 · 距触发 6秒", "Threshold 0.10 · 6s left")
                    accent: view.pink; ratio: .4
                }
                EventCell {
                    width: (parent.width - parent.spacing) / 2; height: parent.height
                    title: view.tr("失败惩罚 ", "Failures ") + (view.active ? "0/2" : "1/2")
                    value: view.tr("回家 1/2", "Trips 1/2")
                    detail: view.active ? view.tr("惩罚中", "Penalty active")
                            : view.tr("累计 63.5/100 RP", "Total 63.5/100 RP")
                    accent: view.active ? view.alert : view.violet
                    ratio: view.active ? view.remaining / 3 : .635
                }
            }
        }
        ManakaHudPreview {
            id: wave
            width: parent.width; height: 72 * view.factor
            options: view.options
        }
    }
    Rectangle {
        id: timerPanel
        anchors.centerIn: parent
        visible: view.active
        width: 258; height: 146; scale: view.centerFactor
        color: "#e8130717"
        Rule { color: view.alert; opacity: 1 }
        Rule { anchors.bottom: parent.bottom; color: view.pink; opacity: .45 }
        Text {
            anchors.horizontalCenter: parent.horizontalCenter; y: 10
            text: view.tr("失败惩罚", "Failure")
            color: "#ff94ad"; font.pixelSize: 16; font.bold: true
        }
        Repeater {
            model: 12
            Rectangle {
                required property int index
                x: index < 6 ? 22 + index * 5.4 : 233 - (index - 6) * 5.4
                width: 2.6; height: [4, 10, 20, 13, 6, 3][index % 6]
                y: 22 - height / 2; color: view.pink
            }
        }
        Text {
            id: digits
            anchors.centerIn: parent; text: Math.ceil(view.remaining)
            color: "#ffc9d4"; font.pixelSize: 68; font.bold: true
        }
        Text {
            anchors.left: digits.right; anchors.leftMargin: 6
            anchors.baseline: digits.baseline
            text: view.tr("秒", "s")
            color: view.violet; font.pixelSize: 15; font.bold: true
        }
        Rectangle {
            x: 21; y: 128; width: 216; height: 5; color: "#30ff4d61"
            Rectangle { height: parent.height; width: parent.width * view.remaining / 3; color: view.alert }
        }
    }
}
