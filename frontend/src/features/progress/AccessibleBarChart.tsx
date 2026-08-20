/**
 * A small, dependency-free bar chart with a built-in text alternative.
 *
 * Charts must have text alternatives (docs/PRODUCT.md accessibility, P5-003
 * acceptance). Rather than rely on a canvas/SVG library, this renders semantic
 * bars sized with CSS and, crucially, an offscreen data table conveying the
 * same values to assistive tech. The visual bars are marked aria-hidden so a
 * screen reader hears the table, not decorative geometry.
 */
import { View } from '@adobe/react-spectrum';

export interface BarDatum {
  label: string;
  value: number;
  /** Optional secondary value shown in the text table (e.g. correct count). */
  secondary?: number;
  secondaryLabel?: string;
}

export function AccessibleBarChart({
  title,
  data,
  valueLabel = 'Value',
  testId,
}: {
  title: string;
  data: BarDatum[];
  valueLabel?: string;
  testId?: string;
}) {
  const max = Math.max(1, ...data.map((d) => d.value));
  const hasSecondary = data.some((d) => d.secondary != null);
  const secondaryLabel = data.find((d) => d.secondaryLabel)?.secondaryLabel ?? 'Secondary';

  return (
    <View data-testid={testId}>
      {/* Visual bars: decorative; the table below is the accessible source. */}
      <div
        aria-hidden="true"
        style={{
          display: 'flex',
          alignItems: 'flex-end',
          gap: '4px',
          height: '120px',
          padding: '4px 0',
        }}
      >
        {data.map((d) => (
          <div
            key={d.label}
            title={`${d.label}: ${d.value}`}
            style={{
              flex: 1,
              minWidth: '3px',
              height: `${Math.round((d.value / max) * 100)}%`,
              backgroundColor:
                d.value > 0
                  ? 'var(--spectrum-global-color-blue-500, #2680eb)'
                  : 'var(--spectrum-global-color-gray-300, #d3d3d3)',
              borderRadius: '2px 2px 0 0',
            }}
          />
        ))}
      </div>
      {/* Text alternative: a real table with the same data. */}
      <table
        data-testid={testId ? `${testId}-table` : undefined}
        style={{
          borderCollapse: 'collapse',
          width: '100%',
          fontSize: '0.8rem',
          marginTop: 'var(--spectrum-global-dimension-size-100, 8px)',
        }}
      >
        <caption style={{ textAlign: 'left', fontWeight: 600 }}>{title}</caption>
        <thead>
          <tr>
            <th scope="col" style={cellStyle}>
              Label
            </th>
            <th scope="col" style={cellStyle}>
              {valueLabel}
            </th>
            {hasSecondary ? (
              <th scope="col" style={cellStyle}>
                {secondaryLabel}
              </th>
            ) : null}
          </tr>
        </thead>
        <tbody>
          {data.map((d) => (
            <tr key={d.label}>
              <th scope="row" style={cellStyle}>
                {d.label}
              </th>
              <td style={cellStyle}>{d.value}</td>
              {hasSecondary ? <td style={cellStyle}>{d.secondary ?? 0}</td> : null}
            </tr>
          ))}
        </tbody>
      </table>
    </View>
  );
}

const cellStyle: React.CSSProperties = {
  border: '1px solid var(--spectrum-global-color-gray-300, #d3d3d3)',
  padding: '2px 6px',
  textAlign: 'left',
};
