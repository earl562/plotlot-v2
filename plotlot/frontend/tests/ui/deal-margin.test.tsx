import { render, screen } from "@testing-library/react";
import { expect, it } from "vitest";
import DealHeroCard from "@/components/DealHeroCard";

it("withholds the displayed margin for an omitted cost but honors an explicit zero", () => {
  // Exercise the JSON wire shape: an older report can omit a currently required field.
  const card = (soft_costs?: number) => <DealHeroCard dealType="land_deal" report={JSON.parse(
    JSON.stringify({ pro_forma: { gross_development_value: 1000, hard_costs: 600, max_land_price: 200, soft_costs } })
  )} />;
  const { rerender } = render(card());
  const margin = () => screen.getByText("Dev Margin").nextElementSibling;
  expect(margin()).toHaveTextContent("N/A");
  rerender(card(0));
  expect(margin()).toHaveTextContent("20.0%");
  rerender(card(100));
  expect(margin()).toHaveTextContent("10.0%");
});
