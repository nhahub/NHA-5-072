import httpx
import pytest
from src.tools.property_search import PropertySearchTool, PropertySearchParams
from src.tools.property_details import PropertyDetailsTool, PropertyDetailsParams
from src.tools.developer_lookup import DeveloperLookupTool, DeveloperLookupParams
from src.tools.installment_calc import InstallmentCalcTool, InstallmentCalcParams
from src.tools.property_valuation import PropertyValuationTool, PropertyValuationParams
from src.tools.macro_context import MacroContextTool, MacroContextParams
from src.tools.investment_advisor import InvestmentAdvisorTool, InvestmentAdvisorParams
from src.tools.rag_retriever import RAGRetrieverTool, RAGRetrieverParams
from src.tools.web_search import WebSearchTool, WebSearchParams
from src.tools.web_scraper import WebScraperTool, WebScraperParams
from src.tools.registry import default_registry


def test_property_search_tool():
    tool = PropertySearchTool()
    res = tool.execute(PropertySearchParams(location="New Cairo", max_results=3))
    assert res.success
    assert len(res.data) > 0
    assert len(res.evidence_records) > 0
    assert "New Cairo" in res.data[0]["location"]


def test_property_search_location_alias():
    tool = PropertySearchTool()
    res = tool.execute(PropertySearchParams(location="Fifth Settlement", max_results=3))
    assert res.success
    assert len(res.data) > 0


def test_property_details_tool():
    tool = PropertyDetailsTool()
    res = tool.execute(PropertyDetailsParams(property_id="PROP_001"))
    assert res.success
    assert res.data["project_name"] == "Mivida"
    assert len(res.evidence_records) == 1


def test_developer_lookup_tool():
    tool = DeveloperLookupTool()
    res = tool.execute(DeveloperLookupParams(developer_name="SODIC"))
    assert res.success
    assert res.data["name"] == "SODIC"
    assert res.data["total_delivered_units"] > 10000


def test_installment_calc_tool():
    tool = InstallmentCalcTool()
    res = tool.execute(
        InstallmentCalcParams(
            total_price=8_000_000.0,
            down_payment_pct=10.0,
            duration_years=8.0,
            frequency="quarterly",
        )
    )
    assert res.success
    assert res.data["down_payment"] == 800_000.0
    assert res.data["number_of_installments"] == 32
    assert res.data["npv_present_value_egp"] < 8_000_000.0


def test_property_valuation_tool():
    tool = PropertyValuationTool()
    res = tool.execute(
        PropertyValuationParams(
            location="New Cairo",
            property_type="apartment",
            area_sqm=160.0,
            bedrooms=3,
            finishing="semi_finished",
            asking_price_egp=19_000_000.0,
        )
    )
    assert res.success
    assert res.data["predicted_fair_price_egp"] > 0
    assert res.data["deal_verdict"] == "overpriced"
    assert len(res.data["comparables"]) >= 3


def test_macro_context_tool():
    tool = MacroContextTool()
    res = tool.execute(MacroContextParams(location="Ras El Hekma"))
    assert res.success
    assert res.data["district"] == "North Coast"
    assert res.data["egp_per_usd"] > 0
    assert res.data["bank_cd_benchmark_pct"] > 0


def test_investment_advisor_tool():
    tool = InvestmentAdvisorTool()
    res = tool.execute(
        InvestmentAdvisorParams(
            location="New Cairo",
            budget_max=15_000_000.0,
            available_down_payment=2_000_000.0,
            monthly_installment_capacity=130_000.0,
            investment_goal="capital_growth",
            holding_period_years=5,
        )
    )
    assert res.success
    assert len(res.data["recommended_options"]) >= 1
    top = res.data["recommended_options"][0]
    assert top["rank"] == 1
    assert len(top["alternative_strategies"]) == 2


def test_tool_registry_get_tool():
    tool = default_registry.get_tool("PropertySearchTool")
    assert tool.name == "PropertySearchTool"
    assert default_registry["PropertySearchTool"].name == "PropertySearchTool"
    assert default_registry.get_tool("PropertyValuationTool").name == "PropertyValuationTool"
    assert default_registry.get_tool("MacroContextTool").name == "MacroContextTool"
    assert default_registry.get_tool("InvestmentAdvisorTool").name == "InvestmentAdvisorTool"

    with pytest.raises(KeyError):
        default_registry.get_tool("NonExistentTool")


def test_web_search_tool():
    tool = WebSearchTool()
    res = tool.execute(WebSearchParams(query="New Cairo real estate average price per sqm", max_results=2))
    assert res.success
    assert len(res.evidence_records) > 0
    assert res.evidence_records[0].source_type == "web_search"


def test_web_scraper_tool_schema_and_execution(monkeypatch):
    html_sample = """
    <html>
      <head><title>SODIC Villette New Cairo</title></head>
      <body>
        <h1>Villette Residences</h1>
        <p>Starting price 14,500,000 EGP for a 170 sqm apartment with 10% down and 8 years installments.</p>
      </body>
    </html>
    """

    class MockResponse:
        status_code = 200
        text = html_sample

    class MockClient:
        def __init__(self, *args, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            return False

        def get(self, url, headers=None):
            return MockResponse()

    monkeypatch.setattr(httpx, "Client", MockClient)
    tool = WebScraperTool()
    res = tool.execute(WebScraperParams(url="https://example.com", extract_financials=True))
    assert res.success
    assert "example" in res.data["url"].lower()
    assert res.data["title"] == "SODIC Villette New Cairo"
    assert "price_mentions" in res.data["extracted_figures"]
    assert len(res.evidence_records) == 1
    assert res.evidence_records[0].source_type == "web_scraping"
