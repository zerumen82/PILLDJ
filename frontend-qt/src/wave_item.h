#pragma once
#include <QColor>
#include <QQuickItem>
#include <QVariantList>
#include <QtQml/qqmlregistration.h>

namespace pilldj {
class WaveItem : public QQuickItem {
    Q_OBJECT
    QML_ELEMENT
    Q_PROPERTY(QVariantList samples READ samples WRITE setSamples NOTIFY samplesChanged)
    Q_PROPERTY(QColor color READ color WRITE setColor NOTIFY colorChanged)
  public:
    explicit WaveItem(QQuickItem *parent = nullptr);
    QVariantList samples() const {
        return m_samples;
    }
    QColor color() const {
        return m_color;
    }
    void setSamples(const QVariantList &samples);
    void setColor(const QColor &color);
  signals:
    void samplesChanged();
    void colorChanged();

  protected:
    QSGNode *updatePaintNode(QSGNode *old, UpdatePaintNodeData *) override;
    void geometryChange(const QRectF &newGeometry, const QRectF &oldGeometry) override;

  private:
    QVariantList m_samples;
    QColor m_color;
    double m_peak = 0;
};
} // namespace pilldj
