"""
Django ORM models for the B100 Intelligence star schema.
Maps to the PostgreSQL warehouse tables created by ETL Script 3.

Dimension Tables: DimCompany, DimYear, DimSector, DimHealthLabel
Fact Tables: FactProfitLoss, FactBalanceSheet, FactCashFlow,
             FactAnalysis, FactMLScores, FactProsCons
"""
from django.db import models


# ============================================================
# DIMENSION TABLES
# ============================================================

class DimSector(models.Model):
    """Sector dimension - business sectors for Nifty 100 companies."""
    sector_id = models.AutoField(primary_key=True)
    sector_name = models.CharField(max_length=100, unique=True)
    sector_code = models.CharField(max_length=20, blank=True, null=True)
    description = models.TextField(blank=True, null=True)

    class Meta:
        db_table = 'dim_sector'
        ordering = ['sector_name']
        verbose_name = 'Sector'
        verbose_name_plural = 'Sectors'

    def __str__(self):
        return self.sector_name


class DimHealthLabel(models.Model):
    """Health label dimension - score range to label mapping."""
    label_id = models.AutoField(primary_key=True)
    label_name = models.CharField(max_length=20, unique=True)
    min_score = models.DecimalField(max_digits=5, decimal_places=2)
    max_score = models.DecimalField(max_digits=5, decimal_places=2)
    color_hex = models.CharField(max_length=7)

    class Meta:
        db_table = 'dim_health_label'
        ordering = ['-min_score']
        verbose_name = 'Health Label'
        verbose_name_plural = 'Health Labels'

    def __str__(self):
        return f"{self.label_name} ({self.min_score}-{self.max_score})"



class DimCompany(models.Model):
    """Company dimension - master data for each Nifty 100 company."""
    symbol = models.CharField(max_length=20, primary_key=True)
    company_name = models.CharField(max_length=255, blank=True, null=True)
    sector = models.CharField(max_length=100, blank=True, null=True, db_index=True)
    sub_sector = models.CharField(max_length=100, blank=True, null=True)
    company_logo = models.TextField(blank=True, null=True)
    website = models.CharField(max_length=500, blank=True, null=True)
    nse_url = models.TextField(blank=True, null=True)
    bse_url = models.TextField(blank=True, null=True)
    about_company = models.TextField(blank=True, null=True)
    face_value = models.DecimalField(max_digits=10, decimal_places=2, null=True)
    book_value = models.DecimalField(max_digits=12, decimal_places=2, null=True)
    roce = models.DecimalField(max_digits=8, decimal_places=2, null=True)
    roe = models.DecimalField(max_digits=8, decimal_places=2, null=True)
    market_cap = models.DecimalField(max_digits=15, decimal_places=2, null=True)
    dividend_yield = models.DecimalField(max_digits=6, decimal_places=2, null=True)
    stock_pe = models.DecimalField(max_digits=10, decimal_places=2, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'dim_company'
        ordering = ['symbol']
        verbose_name = 'Company'
        verbose_name_plural = 'Companies'

    def __str__(self):
        return f"{self.symbol} - {self.company_name or ''}"

    @property
    def latest_health_score(self):
        """Get the most recent ML health score."""
        score = self.ml_scores.order_by('-computed_at').first()
        return score

    @property
    def health_label(self):
        """Get current health label."""
        score = self.latest_health_score
        if score:
            return score.health_label
        return 'N/A'

    @property
    def overall_score(self):
        """Get current overall score."""
        score = self.latest_health_score
        if score:
            return float(score.overall_score)
        return None


class DimYear(models.Model):
    """Year dimension - fiscal year periods."""
    year_id = models.AutoField(primary_key=True)
    year_label = models.CharField(max_length=20, unique=True)
    fiscal_year = models.IntegerField(null=True)
    is_ttm = models.BooleanField(default=False)
    is_half_year = models.BooleanField(default=False)
    sort_order = models.IntegerField(default=0)

    class Meta:
        db_table = 'dim_year'
        ordering = ['sort_order']
        verbose_name = 'Year'
        verbose_name_plural = 'Years'

    def __str__(self):
        return self.year_label



# ============================================================
# FACT TABLES
# ============================================================

class FactProfitLoss(models.Model):
    """Fact table - Profit and Loss data per company per year."""
    company = models.ForeignKey(DimCompany, on_delete=models.CASCADE,
                                db_column='symbol', related_name='profit_loss')
    year = models.ForeignKey(DimYear, on_delete=models.CASCADE,
                             db_column='year_id', related_name='profit_loss')
    sales = models.DecimalField(max_digits=15, decimal_places=2, null=True)
    expenses = models.DecimalField(max_digits=15, decimal_places=2, null=True)
    operating_profit = models.DecimalField(max_digits=15, decimal_places=2, null=True)
    opm_pct = models.DecimalField(max_digits=8, decimal_places=2, null=True)
    other_income = models.DecimalField(max_digits=15, decimal_places=2, null=True)
    interest = models.DecimalField(max_digits=15, decimal_places=2, null=True)
    depreciation = models.DecimalField(max_digits=15, decimal_places=2, null=True)
    profit_before_tax = models.DecimalField(max_digits=15, decimal_places=2, null=True)
    tax_pct = models.DecimalField(max_digits=8, decimal_places=2, null=True)
    net_profit = models.DecimalField(max_digits=15, decimal_places=2, null=True)
    eps = models.DecimalField(max_digits=10, decimal_places=2, null=True)
    dividend_payout_pct = models.DecimalField(max_digits=8, decimal_places=2, null=True)
    # Computed columns
    net_profit_margin_pct = models.DecimalField(max_digits=8, decimal_places=2, null=True)
    expense_ratio_pct = models.DecimalField(max_digits=8, decimal_places=2, null=True)
    interest_coverage = models.DecimalField(max_digits=10, decimal_places=2, null=True)
    asset_turnover = models.DecimalField(max_digits=8, decimal_places=4, null=True)
    return_on_assets = models.DecimalField(max_digits=8, decimal_places=2, null=True)

    class Meta:
        db_table = 'fact_profit_loss'
        unique_together = ('company', 'year')
        ordering = ['company', 'year']
        verbose_name = 'Profit & Loss'
        verbose_name_plural = 'Profit & Loss'

    def __str__(self):
        return f"{self.company_id} - {self.year}"


class FactBalanceSheet(models.Model):
    """Fact table - Balance Sheet data per company per year."""
    company = models.ForeignKey(DimCompany, on_delete=models.CASCADE,
                                db_column='symbol', related_name='balance_sheets')
    year = models.ForeignKey(DimYear, on_delete=models.CASCADE,
                             db_column='year_id', related_name='balance_sheets')
    equity_capital = models.DecimalField(max_digits=15, decimal_places=2, null=True)
    reserves = models.DecimalField(max_digits=15, decimal_places=2, null=True)
    borrowings = models.DecimalField(max_digits=15, decimal_places=2, null=True)
    other_liabilities = models.DecimalField(max_digits=15, decimal_places=2, null=True)
    total_liabilities = models.DecimalField(max_digits=15, decimal_places=2, null=True)
    fixed_assets = models.DecimalField(max_digits=15, decimal_places=2, null=True)
    cwip = models.DecimalField(max_digits=15, decimal_places=2, null=True)
    investments = models.DecimalField(max_digits=15, decimal_places=2, null=True)
    other_assets = models.DecimalField(max_digits=15, decimal_places=2, null=True)
    total_assets = models.DecimalField(max_digits=15, decimal_places=2, null=True)
    # Computed columns
    debt_to_equity = models.DecimalField(max_digits=10, decimal_places=4, null=True)
    equity_ratio = models.DecimalField(max_digits=8, decimal_places=4, null=True)

    class Meta:
        db_table = 'fact_balance_sheet'
        unique_together = ('company', 'year')
        ordering = ['company', 'year']
        verbose_name = 'Balance Sheet'
        verbose_name_plural = 'Balance Sheets'

    def __str__(self):
        return f"{self.company_id} - {self.year}"



class FactCashFlow(models.Model):
    """Fact table - Cash Flow data per company per year."""
    company = models.ForeignKey(DimCompany, on_delete=models.CASCADE,
                                db_column='symbol', related_name='cash_flows')
    year = models.ForeignKey(DimYear, on_delete=models.CASCADE,
                             db_column='year_id', related_name='cash_flows')
    operating_activity = models.DecimalField(max_digits=15, decimal_places=2, null=True)
    investing_activity = models.DecimalField(max_digits=15, decimal_places=2, null=True)
    financing_activity = models.DecimalField(max_digits=15, decimal_places=2, null=True)
    net_cash_flow = models.DecimalField(max_digits=15, decimal_places=2, null=True)
    free_cash_flow = models.DecimalField(max_digits=15, decimal_places=2, null=True)
    cash_conversion_ratio = models.DecimalField(max_digits=10, decimal_places=4, null=True)

    class Meta:
        db_table = 'fact_cash_flow'
        unique_together = ('company', 'year')
        ordering = ['company', 'year']
        verbose_name = 'Cash Flow'
        verbose_name_plural = 'Cash Flows'

    def __str__(self):
        return f"{self.company_id} - {self.year}"


class FactAnalysis(models.Model):
    """Fact table - CAGR and growth analysis metrics."""
    company = models.ForeignKey(DimCompany, on_delete=models.CASCADE,
                                db_column='symbol', related_name='analysis')
    metric_name = models.CharField(max_length=100)
    period_label = models.CharField(max_length=10)
    value_pct = models.DecimalField(max_digits=10, decimal_places=2, null=True)

    class Meta:
        db_table = 'fact_analysis'
        unique_together = ('company', 'metric_name', 'period_label')
        ordering = ['company', 'metric_name']
        verbose_name = 'Analysis Metric'
        verbose_name_plural = 'Analysis Metrics'

    def __str__(self):
        return f"{self.company_id} - {self.metric_name} ({self.period_label})"


class FactMLScores(models.Model):
    """Fact table - ML-generated health scores per company."""
    company = models.ForeignKey(DimCompany, on_delete=models.CASCADE,
                                db_column='symbol', related_name='ml_scores')
    computed_at = models.DateTimeField(auto_now_add=True)
    overall_score = models.DecimalField(max_digits=5, decimal_places=2, null=True)
    profitability_score = models.DecimalField(max_digits=5, decimal_places=2, null=True)
    growth_score = models.DecimalField(max_digits=5, decimal_places=2, null=True)
    leverage_score = models.DecimalField(max_digits=5, decimal_places=2, null=True)
    cashflow_score = models.DecimalField(max_digits=5, decimal_places=2, null=True)
    dividend_score = models.DecimalField(max_digits=5, decimal_places=2, null=True)
    trend_score = models.DecimalField(max_digits=5, decimal_places=2, null=True)
    health_label = models.CharField(max_length=20, null=True)

    class Meta:
        db_table = 'fact_ml_scores'
        unique_together = ('company', 'computed_at')
        ordering = ['-computed_at']
        verbose_name = 'ML Health Score'
        verbose_name_plural = 'ML Health Scores'

    def __str__(self):
        return f"{self.company_id} - {self.overall_score} ({self.health_label})"


class FactProsCons(models.Model):
    """Fact table - Pros and cons per company."""
    SOURCE_CHOICES = [
        ('MANUAL', 'Manual'),
        ('ML', 'ML Generated'),
    ]

    company = models.ForeignKey(DimCompany, on_delete=models.CASCADE,
                                db_column='symbol', related_name='pros_cons')
    is_pro = models.BooleanField()
    category = models.CharField(max_length=100, blank=True, null=True)
    text = models.TextField()
    source = models.CharField(max_length=20, choices=SOURCE_CHOICES, default='MANUAL')
    confidence = models.DecimalField(max_digits=3, decimal_places=2, default=1.0)
    generated_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'fact_pros_cons'
        unique_together = ('company', 'text')
        ordering = ['company', '-is_pro']
        verbose_name = 'Pro/Con'
        verbose_name_plural = 'Pros & Cons'

    def __str__(self):
        prefix = "PRO" if self.is_pro else "CON"
        return f"[{prefix}] {self.company_id}: {self.text[:50]}"
