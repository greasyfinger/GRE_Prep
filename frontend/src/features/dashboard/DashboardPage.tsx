import { Heading, Text, View } from '@adobe/react-spectrum';

export function DashboardPage() {
  return (
    <View data-testid="dashboard-page">
      <Heading level={2}>Dashboard</Heading>
      <Text>Your daily study overview will appear here.</Text>
    </View>
  );
}
