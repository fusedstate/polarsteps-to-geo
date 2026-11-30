import QtQuick 2.15
import QtQuick.Controls 2.15
import QtQuick.Dialogs 6.2
import QtQuick.Layouts 1.15

ApplicationWindow {
    visible: true
    width: 1000
    height: 700
    minimumWidth: 760
    minimumHeight: 520
    title: "Polarsteps to Geo"

    FileDialog {
        id: importDialog
        title: "Import Polarsteps locations JSON"
        nameFilters: ["JSON files (*.json)", "All files (*)"]
        onAccepted: controller.importFile(String(selectedFile))
    }

    FileDialog {
        id: exportDialog
        title: "Export track as GPX"
        fileMode: FileDialog.SaveFile
        nameFilters: ["GPX files (*.gpx)"]
        defaultSuffix: "gpx"
        onAccepted: controller.exportSelected(String(selectedFile))
    }

    RowLayout {
        anchors.fill: parent
        anchors.margins: 16
        spacing: 16

        ColumnLayout {
            Layout.preferredWidth: 290
            Layout.fillHeight: true
            spacing: 10

            Button {
                text: "Import JSON..."
                Layout.fillWidth: true
                onClicked: importDialog.open()
            }

            Label {
                text: "Tracks"
                font.bold: true
            }

            ListView {
                id: trackList
                Layout.fillWidth: true
                Layout.fillHeight: true
                clip: true
                model: controller.tracks
                delegate: ItemDelegate {
                    width: trackList.width
                    highlighted: modelData.id === controller.selectedId
                    text: modelData.name + " (" + modelData.pointCount + ")"
                    onClicked: controller.selectTrack(modelData.id)
                }
            }

            Label { text: "Track name (optional)" }
            TextField {
                id: nameField
                Layout.fillWidth: true
                placeholderText: "Track name"
                text: controller.selectedName
            }
            Button {
                text: "Rename"
                Layout.fillWidth: true
                onClicked: controller.renameSelected(nameField.text)
            }

            Label { text: "Exclude point range (inclusive, zero-based)" }
            RowLayout {
                Layout.fillWidth: true
                TextField {
                    id: rangeStart
                    Layout.fillWidth: true
                    placeholderText: "From"
                    validator: IntValidator { bottom: 0 }
                }
                TextField {
                    id: rangeEnd
                    Layout.fillWidth: true
                    placeholderText: "To"
                    validator: IntValidator { bottom: 0 }
                }
            }
            Button {
                text: "Exclude range"
                Layout.fillWidth: true
                enabled: rangeStart.acceptableInput && rangeEnd.acceptableInput
                onClicked: controller.excludeRange(
                    parseInt(rangeStart.text), parseInt(rangeEnd.text))
            }
            Button {
                text: "Export selected as GPX..."
                Layout.fillWidth: true
                enabled: controller.selectedId !== ""
                onClicked: exportDialog.open()
            }
        }

        ColumnLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            Label {
                text: "Geographic track view (longitude / latitude)"
                font.bold: true
            }
            Canvas {
                id: mapCanvas
                Layout.fillWidth: true
                Layout.fillHeight: true
                onWidthChanged: requestPaint()
                onHeightChanged: requestPaint()

                Connections {
                    target: controller
                    function onChanged() {
                        mapCanvas.requestPaint()
                        if (!nameField.activeFocus)
                            nameField.text = controller.selectedName
                    }
                }

                onPaint: {
                    const ctx = getContext("2d")
                    ctx.reset()
                    ctx.fillStyle = "#f4f6f7"
                    ctx.fillRect(0, 0, width, height)
                    ctx.strokeStyle = "#d5dadd"
                    ctx.lineWidth = 1
                    for (let i = 1; i < 5; i++) {
                        let x = width * i / 5
                        let y = height * i / 5
                        ctx.beginPath(); ctx.moveTo(x, 0); ctx.lineTo(x, height); ctx.stroke()
                        ctx.beginPath(); ctx.moveTo(0, y); ctx.lineTo(width, y); ctx.stroke()
                    }

                    const segments = controller.selectedSegments
                    let all = []
                    for (let s = 0; s < segments.length; s++)
                        all = all.concat(segments[s])
                    if (all.length === 0)
                        return
                    let minLon = all[0].lon, maxLon = all[0].lon
                    let minLat = all[0].lat, maxLat = all[0].lat
                    for (let i = 1; i < all.length; i++) {
                        minLon = Math.min(minLon, all[i].lon)
                        maxLon = Math.max(maxLon, all[i].lon)
                        minLat = Math.min(minLat, all[i].lat)
                        maxLat = Math.max(maxLat, all[i].lat)
                    }
                    const lonSpan = Math.max(maxLon - minLon, 0.000001)
                    const latSpan = Math.max(maxLat - minLat, 0.000001)
                    function px(point) { return 24 + (point.lon - minLon) / lonSpan * (width - 48) }
                    function py(point) { return height - 24 - (point.lat - minLat) / latSpan * (height - 48) }
                    ctx.strokeStyle = "#1769aa"
                    ctx.fillStyle = "#1769aa"
                    ctx.lineWidth = 2
                    for (let s = 0; s < segments.length; s++) {
                        const points = segments[s]
                        if (points.length === 0) continue
                        ctx.beginPath()
                        ctx.moveTo(px(points[0]), py(points[0]))
                        for (let i = 1; i < points.length; i++)
                            ctx.lineTo(px(points[i]), py(points[i]))
                        ctx.stroke()
                        if (points.length === 1) {
                            ctx.beginPath()
                            ctx.arc(px(points[0]), py(points[0]), 3, 0, Math.PI * 2)
                            ctx.fill()
                        }
                    }
                }
            }
            Label {
                Layout.fillWidth: true
                wrapMode: Text.Wrap
                text: controller.status + "  |  Point ranges use the original chronological order."
            }
        }
    }
}
