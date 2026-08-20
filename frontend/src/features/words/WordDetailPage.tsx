import { useQuery } from '@tanstack/react-query';
import { Heading, View } from '@adobe/react-spectrum';
import { useParams } from 'react-router-dom';
import { fetchWord } from '../../api/catalog';
import { ApiError, NetworkError } from '../../api/client';
import { BackendUnavailable, ErrorState, LoadingState } from '../../components/states';
import { WordReveal } from '../study/WordReveal';
import { TutorPanel } from '../tutor/TutorPanel';

/**
 * Standalone word detail: the curated definition plus sourced enrichment
 * (etymology, pronunciation, relations) with accessible attribution. This is
 * also where the tutor panel lives (P4-007).
 */
export function WordDetailPage() {
  const { slug } = useParams();

  const { data, isPending, isError, error, refetch } = useQuery({
    queryKey: ['word', slug],
    queryFn: ({ signal }) => fetchWord(slug!, signal),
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

  return (
    <View data-testid="word-detail-page">
      <Heading level={1}>{data.word}</Heading>
      <WordReveal word={data} />
      <TutorPanel slug={data.slug} />
    </View>
  );
}
