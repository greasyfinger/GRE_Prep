import { useQuery } from '@tanstack/react-query';
import {
  Cell,
  Column,
  Content,
  Heading,
  IllustratedMessage,
  Link,
  Row,
  TableBody,
  TableHeader,
  TableView,
  View,
} from '@adobe/react-spectrum';
import { useParams } from 'react-router-dom';
import { fetchPile, type PileName } from '../../api/catalog';
import { ApiError, NetworkError } from '../../api/client';
import { BackendUnavailable, ErrorState, LoadingState } from '../../components/states';
import { MoveButton } from '../study/MoveButton';

const PILE_LABELS: Record<PileName, string> = {
  not_done: 'Not Done',
  revision: 'Revision',
  done: 'Done',
};

const VALID_PILES: PileName[] = ['not_done', 'revision', 'done'];

function isPileName(value: string | undefined): value is PileName {
  return value != null && (VALID_PILES as string[]).includes(value);
}

export function PilePage() {
  const { pile } = useParams();

  if (!isPileName(pile)) {
    return (
      <IllustratedMessage>
        <Heading>Unknown pile</Heading>
        <Content>“{pile}” is not a valid pile.</Content>
      </IllustratedMessage>
    );
  }

  return <PileContent pile={pile} />;
}

function PileContent({ pile }: { pile: PileName }) {
  const { data, isPending, isError, error, refetch } = useQuery({
    queryKey: ['pile', pile],
    queryFn: ({ signal }) => fetchPile(pile, { limit: 200 }, signal),
  });

  const label = PILE_LABELS[pile];

  if (isPending) {
    return <LoadingState label={`Loading ${label}`} />;
  }

  if (isError) {
    if (error instanceof NetworkError) {
      return <BackendUnavailable onRetry={() => void refetch()} />;
    }
    const detail = error instanceof ApiError ? error.message : `Could not load ${label}.`;
    return <ErrorState description={detail} onRetry={() => void refetch()} />;
  }

  return (
    <View data-testid={`pile-page-${pile}`}>
      <Heading level={2}>
        {label} <span aria-label={`${data.total} words`}>({data.total})</span>
      </Heading>
      {data.items.length === 0 ? (
        <IllustratedMessage data-testid="empty-state">
          <Heading>Nothing here</Heading>
          <Content>No words are currently in {label}.</Content>
        </IllustratedMessage>
      ) : (
        <TableView aria-label={`${label} words`} density="compact" overflowMode="wrap">
          <TableHeader>
            <Column key="word">Word</Column>
            <Column key="group" align="end">
              Group
            </Column>
            <Column key="action" align="end">
              Action
            </Column>
          </TableHeader>
          <TableBody>
            {data.items.map((w) => (
              <Row key={w.id}>
                <Cell>
                  <Link>
                    <a href={`/words/${w.slug}`}>{w.word}</a>
                  </Link>
                </Cell>
                <Cell>{w.group_number}</Cell>
                <Cell>
                  {pile === 'revision' ? (
                    <MoveButton wordId={w.id} direction="promote" />
                  ) : pile === 'done' ? (
                    <MoveButton wordId={w.id} direction="demote" />
                  ) : (
                    <span aria-hidden="true">—</span>
                  )}
                </Cell>
              </Row>
            ))}
          </TableBody>
        </TableView>
      )}
    </View>
  );
}
