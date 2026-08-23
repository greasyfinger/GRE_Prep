import { useQuery } from '@tanstack/react-query';
import { Flex, Heading, View } from '@adobe/react-spectrum';
import { useParams } from 'react-router-dom';
import { fetchWord } from '../../api/catalog';
import { fetchReveal } from '../../api/study';
import { ApiError, NetworkError } from '../../api/client';
import { BackendUnavailable, ErrorState, LoadingState } from '../../components/states';
import { WordReveal } from '../study/WordReveal';
import { MoveButton } from '../study/MoveButton';
import { TutorPanel } from '../tutor/TutorPanel';

type Pile = 'not_done' | 'revision' | 'done';

/**
 * Derive the word's current pile from its scheduler state, mirroring the
 * backend's derived-pile rules (piles are views over scheduler state):
 * - no state, or state "new" -> Not Done (never introduced)
 * - learning/relearning, or a review card due now/overdue -> Revision
 * - a review card not yet due -> Done
 */
function derivePile(
  state: { state: string; due?: string | null } | null | undefined,
  now: Date = new Date(),
): Pile {
  if (state == null || state.state === 'new') return 'not_done';
  if (state.state === 'learning' || state.state === 'relearning') return 'revision';
  // state === 'review'
  if (state.due != null && new Date(state.due) <= now) return 'revision';
  return 'done';
}

/**
 * Standalone word detail: the curated definition plus sourced enrichment
 * (etymology, pronunciation, relations) with accessible attribution. This is
 * also where the tutor panel lives (P4-007) and where a word can be manually
 * moved between the Revision and Done piles.
 */
export function WordDetailPage() {
  const { slug } = useParams();

  const { data, isPending, isError, error, refetch } = useQuery({
    queryKey: ['word', slug],
    queryFn: ({ signal }) => fetchWord(slug!, signal),
    enabled: slug != null,
  });

  // The scheduler state (for the manual-move control) comes from the reveal
  // endpoint. A failure here must not block the word detail: the move buttons
  // simply stay hidden if we can't determine the pile.
  const revealQuery = useQuery({
    queryKey: ['reveal', slug],
    queryFn: ({ signal }) => fetchReveal(slug!, signal),
    enabled: slug != null,
  });

  if (slug == null) {
    return <ErrorState title="No word selected" />;
  }
  if (isPending) {
    return <LoadingState label="Loading word" />;
  }
  if (isError) {
    if (error instanceof NetworkError) {
      return <BackendUnavailable onRetry={() => void refetch()} />;
    }
    const detail = error instanceof ApiError ? error.message : 'Could not load the word.';
    return <ErrorState description={detail} onRetry={() => void refetch()} />;
  }

  const pile = derivePile(revealQuery.data?.scheduler_state);
  const onMoved = () => void revealQuery.refetch();

  return (
    <View data-testid="word-detail-page">
      <Heading level={1}>{data.word}</Heading>
      {pile === 'revision' ? (
        <Flex marginBottom="size-200">
          <MoveButton wordId={data.id} direction="promote" onMoved={onMoved} />
        </Flex>
      ) : pile === 'done' ? (
        <Flex marginBottom="size-200">
          <MoveButton wordId={data.id} direction="demote" onMoved={onMoved} />
        </Flex>
      ) : null}
      <WordReveal word={data} />
      <TutorPanel slug={data.slug} />
    </View>
  );
}
