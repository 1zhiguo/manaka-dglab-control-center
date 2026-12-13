import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Item {
    id: page
    objectName: "eventPage"
    required property var theme
    property var draft: ({})
    property string savedSnapshot: ""
    property string feedback: ""
    readonly property var state: backend.eventState
    readonly property var waves: backend.assignableWaveforms
    readonly property bool ready: draft.can_stop !== undefined
    readonly property bool dirty: ready && JSON.stringify(draft) !== savedSnapshot
    readonly property bool punishing: state.punishing === true
    readonly property bool atHome: state.atHome === true
    readonly property real remain: state.remaining !== undefined ? state.remaining : 0
    readonly property real rate: state.rpRate !== null && state.rpRate !== undefined ? state.rpRate : -1
    readonly property real stall: state.rpStall !== undefined ? state.rpStall : 0
    readonly property real stallTarget: draft.rp_seconds !== undefined ? draft.rp_seconds : 0
    readonly property real toTrigger: Math.max(0, stallTarget - stall)
    readonly property bool rpPunishing: punishing && state.reason === "can-stop"
    readonly property bool urgent: rpPunishing
                                    ? (remain > 0 && remain <= 10)
                                    : (!punishing && !atHome && stall > 0 && toTrigger <= 10)
    readonly property int failures: state.failures !== undefined ? state.failures : 0
    readonly property real groupEarned: state.groupEarned || 0
    readonly property int returns: state.returns || 0
    readonly property bool settled: state.settledRp !== undefined && state.settledRp !== null
    readonly property real targetRp: state.targetRp !== undefined ? state.targetRp : (draft.target_rp !== undefined ? draft.target_rp : 100)
    // The home-return quota is configurable from 100 to 5000 RP.
    readonly property int targetSetting: Math.min(5000, Math.max(100,
        Math.round((draft.target_rp !== undefined ? draft.target_rp : 100) / 10) * 10))
    readonly property int cols: content.width < 980 ? 1 : 2
    readonly property real colWidth: cols === 1 ? content.width : (content.width - 15) / 2

    function tr(zh, en) { return backend.language === "en" ? en : zh }
    function reload() {
        draft = JSON.parse(JSON.stringify(backend.eventSettings))
        savedSnapshot = JSON.stringify(draft)
    }
    function change(key, value) {
        let copy = JSON.parse(JSON.stringify(draft))
        copy[key] = value
        draft = copy
    }
    function waveIndex() {
        for (let i = 0; i < waves.length; i++) if (waves[i].key === draft.wave) return i
        return -1
    }
    function save() {
        if (!ready) return
        backend.saveEventSettings(draft)
        reload()
        feedback = tr("已保存", "Saved") + " · " + Qt.formatTime(new Date(), "HH:mm:ss")
        feedbackTimer.restart()
    }
    Timer { id: feedbackTimer; interval: 2500; onTriggered: page.feedback = "" }
    Component.onCompleted: reload()
    Connections { target: backend; function onConfigChanged() { if (!page.dirty) page.reload() } }

    component Card: Rectangle {
        default property alias cardData: inner.data
        Layout.fillWidth: true
        Layout.preferredWidth: page.colWidth
        Layout.maximumWidth: page.colWidth
        Layout.minimumWidth: 0
        radius: 18
        color: page.theme.panel
        border.color: page.theme.border
        implicitHeight: inner.implicitHeight + 44
        ColumnLayout {
            id: inner
            anchors.fill: parent
            anchors.margins: 22
            spacing: 12
        }
    }

    component Label: Text {
        color: page.theme.fg
        font.family: "Microsoft YaHei UI"
        font.pixelSize: 12
    }

    component Hint: Text {
        color: page.theme.muted
        font.family: "Microsoft YaHei UI"
        font.pixelSize: 10
        wrapMode: Text.WordWrap
        Layout.fillWidth: true
    }

    ScrollView {
        id: eventScroll
        anchors.fill: parent
        clip: true
        contentWidth: availableWidth
        contentHeight: content.implicitHeight
        ScrollBar.vertical: ScrollBar {
            // Always on keeps availableWidth constant; otherwise the wrapped
            // text height feeds back into the scrollbar and loops the layout.
            policy: ScrollBar.AlwaysOn
            contentItem: Rectangle { implicitWidth: 5; radius: 3; color: page.theme.muted }
            background: Rectangle { color: "transparent" }
        }

        ColumnLayout {
            id: content
            width: parent.width
            spacing: 14

            RowLayout {
                Layout.fillWidth: true
                Layout.preferredWidth: content.width
                Text {
                    text: page.tr("惩罚规则", "Punishment rules")
                    color: page.theme.fg; font.family: "Microsoft YaHei UI"; font.pixelSize: 16; font.weight: Font.DemiBold
                }
                Item { Layout.fillWidth: true }
                Text {
                    text: page.tr("当前场景 ", "Stage ") + backend.stage
                    color: page.theme.muted; font.family: "Microsoft YaHei UI"; font.pixelSize: 10
                    visible: backend.stage !== "—"
                }
                Rectangle {
                    radius: 12; implicitHeight: 28; implicitWidth: banner.implicitWidth + 22
                    color: page.punishing ? Qt.rgba(page.theme.red.r, page.theme.red.g, page.theme.red.b, 0.18) : Qt.rgba(page.theme.green.r, page.theme.green.g, page.theme.green.b, 0.14)
                    border.color: page.punishing ? Qt.rgba(page.theme.red.r, page.theme.red.g, page.theme.red.b, 0.5) : Qt.rgba(page.theme.green.r, page.theme.green.g, page.theme.green.b, 0.35)
                    Text {
                        id: banner; anchors.centerIn: parent
                        color: page.punishing ? page.theme.red : page.theme.green
                        font.family: "Microsoft YaHei UI"; font.pixelSize: 11; font.weight: Font.DemiBold
                        text: page.rpPunishing
                              ? page.tr("惩罚中 ", "Punishing ") + Math.ceil(page.remain) + "s"
                              : (page.punishing ? page.tr("惩罚中", "Punishing")
                                                : (page.atHome ? page.tr("在自宅 · 规则暂停", "At home · paused") : page.tr("待机中", "Idle")))
                    }
                }
            }

            GridLayout {
                Layout.fillWidth: true
                Layout.preferredWidth: content.width
                columns: page.cols
                columnSpacing: 15
                rowSpacing: 14

                // ---------------------------------------------------- 左：不刷RP就会死
                Card {
                    Label { text: page.tr("不刷 RP 就会死模式", "RP or Die mode"); font.pixelSize: 15; font.weight: Font.DemiBold; color: page.theme.accent }
                    RowLayout {
                        Layout.fillWidth: true
                        Hint { Layout.fillWidth: true; text: page.tr("RP 获取速度长期低于阈值时触发惩罚。", "Fires when the RP gain rate stays below the threshold.") }
                        Switch { checked: page.draft.can_stop === true; onToggled: page.change("can_stop", checked) }
                    }
                    RowLayout {
                        Layout.fillWidth: true
                        Label { text: page.tr("速度阈值", "Rate threshold") }
                        Item { Layout.fillWidth: true }
                        Text { text: Number(page.draft.rp_rate !== undefined ? page.draft.rp_rate : 0).toFixed(2) + " RP/s"; color: page.theme.amber; font.family: "Segoe UI"; font.pixelSize: 13; font.weight: Font.DemiBold }
                    }
                    Slider {
                        Layout.fillWidth: true; from: 0; to: 10; stepSize: 0.1
                        value: page.draft.rp_rate !== undefined ? page.draft.rp_rate : 0
                        enabled: page.draft.can_stop === true
                        onMoved: page.change("rp_rate", Math.round(value * 10) / 10)
                    }
                    RowLayout {
                        Layout.fillWidth: true
                        Label { text: page.tr("累计低速时长", "Stall duration") }
                        Item { Layout.fillWidth: true }
                        Text { text: (page.draft.rp_seconds !== undefined ? page.draft.rp_seconds : 0) + " s"; color: page.theme.amber; font.family: "Segoe UI"; font.pixelSize: 13; font.weight: Font.DemiBold }
                    }
                    Slider {
                        Layout.fillWidth: true; from: 1; to: 120; stepSize: 1
                        value: page.draft.rp_seconds !== undefined ? page.draft.rp_seconds : 1
                        enabled: page.draft.can_stop === true
                        onMoved: page.change("rp_seconds", Math.round(value))
                    }
                    Rectangle {
                        Layout.fillWidth: true; implicitHeight: statsA.implicitHeight + 20; radius: 12
                        color: page.theme.panel2; border.color: page.theme.border
                        GridLayout {
                            id: statsA
                            anchors.fill: parent; anchors.margins: 10
                            columns: width < 380 ? 2 : 3
                            columnSpacing: 12; rowSpacing: 8
                            Column {
                                Layout.fillWidth: true; spacing: 2
                                Text { text: page.tr("当前速率", "Current rate"); color: page.theme.muted; font.family: "Microsoft YaHei UI"; font.pixelSize: 9 }
                                Text { text: (page.rate < 0 ? "--" : page.rate.toFixed(2)) + " RP/s"; color: page.theme.amber; font.family: "Segoe UI"; font.pixelSize: 17; font.weight: Font.Bold }
                            }
                            Column {
                                Layout.fillWidth: true; spacing: 2
                                Text { text: page.tr("已停滞 / 目标", "Stalled / target"); color: page.theme.muted; font.family: "Microsoft YaHei UI"; font.pixelSize: 9 }
                                Text {
                                    text: page.atHome ? page.tr("在自宅 · 不计时", "At home · paused")
                                                      : page.stall.toFixed(1) + " s / " + page.stallTarget + " s"
                                    color: page.atHome ? page.theme.muted : page.theme.fg
                                    font.family: page.atHome ? "Microsoft YaHei UI" : "Segoe UI"
                                    font.pixelSize: page.atHome ? 13 : 17
                                    font.weight: Font.DemiBold
                                }
                            }
                            Column {
                                Layout.fillWidth: true; spacing: 2
                                visible: !page.atHome
                                Text { text: page.rpPunishing ? page.tr("惩罚剩余", "Punishment left") : page.tr("距触发", "Until trigger"); color: page.urgent ? page.theme.red : page.theme.muted; font.family: "Microsoft YaHei UI"; font.pixelSize: 9; font.weight: page.urgent ? Font.DemiBold : Font.Normal }
                                Text {
                                    text: page.rpPunishing ? Math.ceil(page.remain) + " s" : page.toTrigger.toFixed(1) + " s"
                                    color: page.urgent ? page.theme.red : page.theme.accent
                                    font.family: "Segoe UI"; font.weight: Font.Bold
                                    font.pixelSize: page.urgent ? 22 : 17
                                    SequentialAnimation on opacity {
                                        running: page.urgent
                                        loops: Animation.Infinite
                                        NumberAnimation { from: 1.0; to: 0.35; duration: 260; easing.type: Easing.InOutQuad }
                                        NumberAnimation { from: 0.35; to: 1.0; duration: 260; easing.type: Easing.InOutQuad }
                                    }
                                }
                            }
                        }
                    }
                }

                // ---------------------------------------------------- 右：失败惩罚
                Card {
                    Label { text: page.tr("失败惩罚模式", "Failure punishment"); font.pixelSize: 15; font.weight: Font.DemiBold; color: page.theme.violet }
                    RowLayout {
                        Layout.fillWidth: true
                        Hint { Layout.fillWidth: true; text: page.tr("游戏失败或 NPC 警觉度满记一次失败。失败与回家分别计数。", "Game over or full NPC alert counts as one failure. Returns are counted separately.") }
                        Switch { checked: page.draft.failure === true; onToggled: page.change("failure", checked) }
                    }
                    RowLayout {
                        Layout.fillWidth: true
                        Hint { Layout.fillWidth: true; text: page.tr("每回家 " + page.draft.trip_count + " 次结算。累计 RP 必须超过 " + page.targetSetting + "，结算后重新累计。", "Every " + page.draft.trip_count + " returns, total RP must exceed " + page.targetSetting + ". The next group starts at zero.") }
                        Switch {
                            checked: page.draft.home_rp_check === true
                            enabled: page.draft.failure === true
                            onToggled: page.change("home_rp_check", checked)
                        }
                    }
                    RowLayout {
                        Layout.fillWidth: true
                        Label { text: page.tr("每组回家次数", "Returns per group") }
                        Item { Layout.fillWidth: true }
                        Text { text: (page.draft.trip_count !== undefined ? page.draft.trip_count : 0) + page.tr(" 次", ""); color: page.theme.violet; font.family: "Segoe UI"; font.pixelSize: 13; font.weight: Font.DemiBold }
                    }
                    Slider {
                        Layout.fillWidth: true; from: 1; to: 99; stepSize: 1
                        value: page.draft.trip_count !== undefined ? page.draft.trip_count : 1
                        enabled: page.draft.failure === true && page.draft.home_rp_check === true
                        onMoved: page.change("trip_count", Math.round(value))
                    }
                    RowLayout {
                        Layout.fillWidth: true
                        Label { text: page.tr("每组累计 RP 阈值", "Group RP threshold") }
                        Item { Layout.fillWidth: true }
                        Text { text: page.targetSetting + " RP"; color: page.theme.amber; font.family: "Segoe UI"; font.pixelSize: 13; font.weight: Font.DemiBold }
                    }
                    Slider {
                        Layout.fillWidth: true; from: 100; to: 5000; stepSize: 10
                        value: page.targetSetting
                        enabled: page.draft.failure === true && page.draft.home_rp_check === true
                        onMoved: page.change("target_rp", Math.round(value / 10) * 10)
                    }
                    RowLayout {
                        Layout.fillWidth: true
                        Label { text: page.tr("触发所需失败次数", "Failure threshold") }
                        Item { Layout.fillWidth: true }
                        Text { text: (page.draft.failure_count !== undefined ? page.draft.failure_count : 0) + page.tr(" 次", ""); color: page.theme.violet; font.family: "Segoe UI"; font.pixelSize: 13; font.weight: Font.DemiBold }
                    }
                    Slider {
                        Layout.fillWidth: true; from: 1; to: 99; stepSize: 1
                        value: page.draft.failure_count !== undefined ? page.draft.failure_count : 1
                        enabled: page.draft.failure === true
                        onMoved: page.change("failure_count", Math.round(value))
                    }
                    Rectangle {
                        Layout.fillWidth: true; implicitHeight: statsB.implicitHeight + 20; radius: 12
                        color: page.theme.panel2; border.color: page.theme.border
                        GridLayout {
                            id: statsB
                            anchors.fill: parent; anchors.margins: 10
                            columns: width < 380 ? 2 : 3
                            columnSpacing: 12; rowSpacing: 8
                            Column {
                                Layout.fillWidth: true; spacing: 2
                                Text { text: page.tr("当前失败", "Failures now"); color: page.theme.muted; font.family: "Microsoft YaHei UI"; font.pixelSize: 9 }
                                Text { text: page.failures + " / " + (page.draft.failure_count !== undefined ? page.draft.failure_count : 0); color: page.theme.violet; font.family: "Segoe UI"; font.pixelSize: 17; font.weight: Font.Bold }
                            }
                            Column {
                                Layout.fillWidth: true; spacing: 2
                                Text { text: page.tr("本组回家次数", "Returns in group"); color: page.theme.muted; font.family: "Microsoft YaHei UI"; font.pixelSize: 9 }
                                Text {
                                    text: page.returns + " / " + page.draft.trip_count
                                    color: page.atHome ? page.theme.muted : page.theme.accent
                                    font.family: "Segoe UI"; font.pixelSize: 15; font.weight: Font.DemiBold
                                }
                            }
                            Column {
                                Layout.fillWidth: true; spacing: 2
                                Text { text: page.settled ? page.tr("上组结算", "Last group") : page.tr("本组累计", "Group RP"); color: page.theme.muted; font.family: "Microsoft YaHei UI"; font.pixelSize: 9 }
                                Text {
                                    text: (page.settled ? page.state.settledRp : page.groupEarned) + " / " + page.targetRp + " RP"
                                    color: page.theme.amber; font.family: "Segoe UI"; font.pixelSize: 15; font.weight: Font.DemiBold
                                }
                            }
                        }
                    }
                }

                // ---------------------------------------------------- 惩罚内容（整行）
                Card {
                    Layout.preferredWidth: content.width
                    Layout.maximumWidth: eventScroll.availableWidth
                    Layout.columnSpan: page.cols
                    Label { text: page.tr("惩罚内容", "Punishment"); font.pixelSize: 15; font.weight: Font.DemiBold; color: page.theme.cyan }
                    Hint { text: page.tr("触发时使用下列波形和档位。在自宅仅结算累计 RP，暂停游戏时停止输出。", "Events use these settings. At home only the group RP check applies. Pausing the game stops output.") }
                    GridLayout {
                        Layout.fillWidth: true
                        columns: width < 520 ? 1 : 2
                        columnSpacing: 18
                        RowLayout {
                            Layout.fillWidth: true
                            Label { text: page.tr("郊狼波形", "Coyote waveform") }
                            Switch { checked: page.draft.coyote === true; onToggled: page.change("coyote", checked) }
                        }
                        ComboBox {
                            Layout.fillWidth: true
                            model: page.waves.map(w => w.name)
                            currentIndex: page.waveIndex()
                            onActivated: { if (currentIndex >= 0) page.change("wave", page.waves[currentIndex].key) }
                        }
                        RowLayout {
                            Layout.fillWidth: true
                            Label { text: page.tr("负鼠档位", "Opossum level") }
                            Switch { checked: page.draft.ovc === true; onToggled: page.change("ovc", checked) }
                        }
                        ComboBox {
                            Layout.fillWidth: true
                            enabled: page.draft.ovc === true
                            model: [page.tr("低档", "Low"), page.tr("中档", "Medium"), page.tr("高档", "High")]
                            currentIndex: page.draft.ovc_level === "low" ? 0 : page.draft.ovc_level === "medium" ? 1 : 2
                            onActivated: page.change("ovc_level", ["low", "medium", "high"][currentIndex])
                        }
                    }
                    RowLayout {
                        Layout.fillWidth: true
                        Label { text: page.tr("惩罚强度", "Punishment strength") }
                        Item { Layout.fillWidth: true }
                        Text { text: (page.draft.strength !== undefined ? page.draft.strength : 0) + " / " + backend.hardCap; color: page.theme.amber; font.family: "Segoe UI"; font.pixelSize: 13; font.weight: Font.DemiBold }
                    }
                    Slider {
                        Layout.fillWidth: true; from: 0; to: 100; stepSize: 1
                        value: Math.min(page.draft.strength !== undefined ? page.draft.strength : 0, backend.hardCap)
                        onMoved: page.change("strength", Math.round(value))
                    }
                    RowLayout {
                        Layout.fillWidth: true
                        Label { text: page.tr("惩罚时长", "Punishment length") }
                        Item { Layout.fillWidth: true }
                        Text { text: (page.draft.punish_seconds !== undefined ? page.draft.punish_seconds : 0) + " s"; color: page.theme.cyan; font.family: "Segoe UI"; font.pixelSize: 13; font.weight: Font.DemiBold }
                    }
                    Slider {
                        Layout.fillWidth: true; from: 1; to: 120; stepSize: 1
                        value: page.draft.punish_seconds !== undefined ? page.draft.punish_seconds : 1
                        onMoved: page.change("punish_seconds", Math.round(value))
                    }
                    Rectangle { Layout.fillWidth: true; Layout.preferredHeight: 1; color: page.theme.border }
                    RowLayout {
                        Layout.fillWidth: true
                        Hint { Layout.fillWidth: true; text: page.tr("在游戏 HUD 显示事件状态", "Show event state in the in-game HUD") }
                        Switch { checked: page.draft.hud === true; onToggled: page.change("hud", checked) }
                    }
                    RowLayout {
                        Layout.fillWidth: true
                        Hint { Layout.fillWidth: true; text: page.dirty ? page.tr("有未保存的修改", "Unsaved changes") : page.feedback }
                        WorkbenchButton { theme: page.theme; text: page.tr("清零计数", "Reset counters"); onClicked: backend.resetEventCounters() }
                        WorkbenchButton { theme: page.theme; text: page.tr("保存", "Save"); highlighted: true; onClicked: page.save() }
                    }
                }
            }
        }
    }
}
