"""
IQ-167 V5.0 ULTRA - Email Templates

Jinja2 HTML email templates for notification delivery.

Templates:
- base.html: Base layout with header/footer
- trade_executed.html: Trade execution confirmation
- risk_alert.html: Risk threshold breach alert
- price_alert.html: Price target notification
- portfolio_summary.html: Daily portfolio summary
- system_alert.html: System status notification
- welcome.html: New user welcome email
- password_reset.html: Password reset request
"""

# Template directory structure:
# email_templates/
# ├── base.html
# ├── trading/
# │   ├── trade_executed.html
# │   ├── order_filled.html
# │   └── order_cancelled.html
# ├── risk/
# │   ├── risk_alert.html
# │   ├── margin_call.html
# │   └── drawdown_warning.html
# ├── market/
# │   ├── price_alert.html
# │   └── volatility_spike.html
# ├── portfolio/
# │   ├── portfolio_summary.html
# │   └── rebalance_complete.html
# ├── system/
# │   ├── system_alert.html
# │   └── maintenance.html
# └── account/
#     ├── welcome.html
#     ├── password_reset.html
#     └── login_alert.html

__all__ = []
