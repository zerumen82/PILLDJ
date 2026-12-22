#include "wave_item.h"
#include <QSGFlatColorMaterial>
#include <QSGGeometryNode>
#include <cmath>

namespace pilldj {
WaveItem::WaveItem(QQuickItem *parent) : QQuickItem(parent) {
    setFlag(ItemHasContents, true);
}
void WaveItem::setSamples(const QVariantList &samples) {
    if (samples == m_samples)
        return;
    m_samples = samples;
    m_peak = 0;
    for (const auto &sample : samples) {
        const auto value = sample.toDouble();
        if (std::isfinite(value))
            m_peak = qMax(m_peak, std::abs(value));
    }
    update();
    emit samplesChanged();
}
void WaveItem::geometryChange(const QRectF &newGeometry, const QRectF &oldGeometry) {
    QQuickItem::geometryChange(newGeometry, oldGeometry);
    if (newGeometry.size() != oldGeometry.size())
        update();
}
void WaveItem::setColor(const QColor &color) {
    if (color != m_color) {
        m_color = color;
        update();
        emit colorChanged();
    }
}
QSGNode *WaveItem::updatePaintNode(QSGNode *old, UpdatePaintNodeData *) {
    auto node = static_cast<QSGGeometryNode *>(old);
    if (!node) {
        node = new QSGGeometryNode;
        auto geometry = new QSGGeometry(QSGGeometry::defaultAttributes_Point2D(), 0);
        geometry->setDrawingMode(QSGGeometry::DrawTriangleStrip);
        node->setGeometry(geometry);
        node->setFlag(QSGNode::OwnsGeometry);
        node->setMaterial(new QSGFlatColorMaterial);
        node->setFlag(QSGNode::OwnsMaterial);
    }
    const auto count = static_cast<int>(m_samples.size());
    auto geometry = node->geometry();
    geometry->allocate(count * 2);
    auto vertices = geometry->vertexDataAsPoint2D();
    for (int i = 0; i < count; ++i) {
        const auto value = m_samples[i].toDouble();
        // Auto-range from this real overview only, matching the prior waveform
        // presentation. This is unrelated to the absolute RMS meter scale.
        const auto amplitude = std::isfinite(value) && m_peak > 0
                                   ? qBound(0., std::abs(value) / m_peak, 1.)
                                   : 0.;
        const auto x = static_cast<float>(i * width() / qMax(1, count - 1));
        vertices[2 * i].set(x, static_cast<float>(height() * (1 - amplitude) / 2));
        vertices[2 * i + 1].set(x, static_cast<float>(height() * (1 + amplitude) / 2));
    }
    static_cast<QSGFlatColorMaterial *>(node->material())->setColor(m_color);
    node->markDirty(QSGNode::DirtyGeometry | QSGNode::DirtyMaterial);
    return node;
}
} // namespace pilldj
