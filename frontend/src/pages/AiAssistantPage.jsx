import ModulePlaceholder from '../components/common/ModulePlaceholder';

export default function AiAssistantPage() {
  return (
    <ModulePlaceholder
      moduleCode="Module D"
      title="AI Trading Research Assistant"
      summary="Ask natural-language research questions and generate structured analytical reports powered by the Gemini API, strictly grounded in verified calculations."
      technology="Gemini API · FastAPI · Verified Metrics"
      plannedFeatures={[
        'Natural-language Q&A over verified trading journal statistics',
        'AI-generated performance reviews citing exact calculated figures',
        'Cross-comparison of strategy backtests and market regime suitability',
        'Structured behavioural audit reports highlighting statistically repeated mistakes',
        'Source metric trace showing which calculated tables backed each response',
      ]}
      guardrails={[
        'The AI must exclusively reference verified backend calculation outputs.',
        'Never allow the assistant to invent prices, trades, backtest metrics, or live quotes.',
        'Load Gemini API credentials strictly from server-side environment variables; never expose keys in the frontend.',
      ]}
      dataNotice="Gemini API integration is not configured yet. Connect GEMINI_API_KEY in backend/.env when Module D is built."
    />
  );
}
