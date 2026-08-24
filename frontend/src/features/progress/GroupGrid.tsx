/**
 * GroupGrid — headline component showing per-group progress.
 *
 * Each row/card shows:
 *  - Group number
 *  - A two-segment progress bar: introduced (blue) + done (green) over the
 *    group total
 *  - Numeric summary (e.g. "10 done · 30 introduced / 50 total")
 *
 * The visual bar is aria-hidden; an underlying data table provides the same
 * values to assistive technology (mirrors AccessibleBarChart's approach).
 * Layout is responsive — wraps from 2-column grid to single column on narrow
 * viewports.
 */
import { Flex, Heading, Text, View } from '@adobe/react-spectrum';
import type { GroupCompletion } from '../../api/analytics';

function pctOf(part: number, total: number): string {
  if (total === 0) return '0%';
  return `${Math.round((part / total) * 100)}%`;
}

interface GroupCardProps {
  group: GroupCompletion;
}

function GroupCard({ group }: GroupCardProps) {
  const { group_number, total, introduced, done } = group;
  const introPct = total === 0 ? 0 : (introduced / total) * 100;
  const donePct = total === 0 ? 0 : (done / total) * 100;

  return (
    <View
      backgroundColor="gray-100"
      borderWidth="thin"
      borderColor="gray-300"
      borderRadius="medium"
      padding="size-200"
      data-testid={`group-card-${group_number}`}
    >
      <Flex direction="column" gap="size-100">
        {/* Group label */}
        <Text UNSAFE_style={{ fontWeight: 700, fontSize: '0.95rem' }}>
          Group {group_number}
        </Text>

        {/* Two-segment bar: done (green) + introduced-but-not-done (blue) */}
        <div
          aria-hidden="true"
          style={{
            position: 'relative',
            height: '10px',
            borderRadius: '5px',
            backgroundColor: 'var(--spectrum-global-color-gray-300, #d3d3d3)',
            overflow: 'hidden',
          }}
        >
          {/* Introduced segment (behind done) */}
          <div
            style={{
              position: 'absolute',
              left: 0,
              top: 0,
              height: '100%',
              width: `${introPct}%`,
              backgroundColor: 'var(--spectrum-global-color-blue-500, #2680eb)',
              borderRadius: '5px',
              transition: 'width 0.3s ease',
            }}
          />
          {/* Done segment (overlays the introduced segment) */}
          <div
            style={{
              position: 'absolute',
              left: 0,
              top: 0,
              height: '100%',
              width: `${donePct}%`,
              backgroundColor: 'var(--spectrum-global-color-green-500, #2d9d78)',
              borderRadius: '5px',
              transition: 'width 0.3s ease',
            }}
          />
        </div>

        {/* Legend: done · introduced / total */}
        <Flex gap="size-200" wrap>
          <Text
            UNSAFE_style={{ fontSize: '0.8rem' }}
            data-testid={`group-card-${group_number}-done-label`}
          >
            <span
              style={{
                display: 'inline-block',
                width: '10px',
                height: '10px',
                borderRadius: '2px',
                backgroundColor: 'var(--spectrum-global-color-green-500, #2d9d78)',
                marginRight: '4px',
                verticalAlign: 'middle',
              }}
            />
            Done {done} ({pctOf(done, total)})
          </Text>
          <Text
            UNSAFE_style={{ fontSize: '0.8rem' }}
            data-testid={`group-card-${group_number}-intro-label`}
          >
            <span
              style={{
                display: 'inline-block',
                width: '10px',
                height: '10px',
                borderRadius: '2px',
                backgroundColor: 'var(--spectrum-global-color-blue-500, #2680eb)',
                marginRight: '4px',
                verticalAlign: 'middle',
              }}
            />
            Introduced {introduced} ({pctOf(introduced, total)})
          </Text>
          <Text UNSAFE_style={{ fontSize: '0.8rem', color: 'var(--spectrum-global-color-gray-600, #6e6e6e)' }}>
            / {total} total
          </Text>
        </Flex>
      </Flex>
    </View>
  );
}

interface GroupGridProps {
  groups: GroupCompletion[];
}

export function GroupGrid({ groups }: GroupGridProps) {
  if (!groups || groups.length === 0) {
    return (
      <Text data-testid="group-grid-empty">No group data yet.</Text>
    );
  }

  return (
    <View data-testid="group-grid">
      {/* Accessible text table (screen-reader primary) */}
      <table
        data-testid="group-grid-table"
        style={{
          position: 'absolute',
          width: '1px',
          height: '1px',
          overflow: 'hidden',
          clip: 'rect(0,0,0,0)',
          whiteSpace: 'nowrap',
        }}
        aria-label="Group completion summary"
      >
        <thead>
          <tr>
            <th scope="col">Group</th>
            <th scope="col">Total</th>
            <th scope="col">Introduced</th>
            <th scope="col">Done</th>
            <th scope="col">% Introduced</th>
            <th scope="col">% Done</th>
          </tr>
        </thead>
        <tbody>
          {groups.map((g) => (
            <tr key={g.group_number}>
              <th scope="row">Group {g.group_number}</th>
              <td>{g.total}</td>
              <td>{g.introduced}</td>
              <td>{g.done}</td>
              <td>{pctOf(g.introduced, g.total)}</td>
              <td>{pctOf(g.done, g.total)}</td>
            </tr>
          ))}
        </tbody>
      </table>

      {/* Visual grid */}
      <Heading level={3} marginBottom="size-200">
        Group completion
      </Heading>
      <div
        aria-hidden="true"
        style={{
          display: 'grid',
          gridTemplateColumns: 'repeat(auto-fill, minmax(220px, 1fr))',
          gap: 'var(--spectrum-global-dimension-size-200, 16px)',
        }}
      >
        {groups.map((g) => (
          <GroupCard key={g.group_number} group={g} />
        ))}
      </div>
    </View>
  );
}
