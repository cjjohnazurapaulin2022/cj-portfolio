"""Readable stock analytics, using existing weekly observations only."""
import numpy as np
import pandas as pd
import streamlit as st
from core.stock_insights import weekly_return_distribution
from core.stock_analytics import (descriptive_statistics, weekly_var, normal_qq,
                                  drawdown_history, stock_correlations)


def render_stock_dashboard(weekly, names, result, currency, source_label):
    st.divider()
    st.subheader('Explore your selected stocks')
    st.write('Choose a stock, then open a tab to explore its past returns, downside risk and distribution. Diversification compares all selected stocks.')
    chosen_tickers = [h['ticker'] for h in result['allocation']]
    distribution_ticker = st.selectbox(
        'Stock to inspect', chosen_tickers,
        format_func=lambda t: f'{names[t]} ({t})',
        key='return_distribution_' + '_'.join(chosen_tickers),
    )
    series = weekly[distribution_ticker]
    stock_returns = series.to_numpy()
    holding = next(h for h in result['allocation'] if h['ticker'] == distribution_ticker)
    position_amount = float(holding['amount'])
    st.caption(f'{names[distribution_ticker]} ({distribution_ticker}) · {len(series)} completed weekly returns · {series.index.min().date()} to {series.index.max().date()} · {source_label}')
    st.write(f"**Your allocation:** {currency} {position_amount:,.2f} ({holding['weight']:.1%} of capital)")
    overview, distribution_tab, downside, diagnostics, diversification = st.tabs(
        ['Overview', 'Distribution', 'Downside risk', 'Diagnostics', 'Diversification'])
    with overview:
        st.markdown('**Weekly return summary**')
        stats = descriptive_statistics(stock_returns)
        concise = stats.iloc[1:7].copy()
        st.dataframe(concise, hide_index=True, width='stretch',
                     column_config={'Value': st.column_config.NumberColumn(format='%.2f')})
        st.caption('Average and median describe a typical week in different ways. Volatility and mean absolute deviation describe variability; neither is a loss limit.')
        with st.expander('More statistics and annualized figures'):
            st.dataframe(stats, hide_index=True, width='stretch',
                         column_config={'Value': st.column_config.NumberColumn(format='%.4f')})
            st.write('Skewness describes asymmetry; excess kurtosis describes tail weight relative to Normal (Normal = 0). Undefined statistics are left blank for constant or insufficient samples.')
            st.caption('Growth of 1 compounds all observed returns. Compound annual growth uses 52 weeks/year. Annualized arithmetic mean = 52 × weekly mean; annualized volatility = √52 × weekly SD and assumes no serial correlation. These are historical summaries, not expected future growth. Mean / volatility is not a risk-free-rate-adjusted Sharpe ratio.')
        st.markdown('**How risk changed: 26-week rolling volatility**')
        if len(series) >= 26:
            rolling = series.rolling(26, min_periods=26).std(ddof=1).dropna().mul(100)
            st.vega_lite_chart(pd.DataFrame({'Week ending': rolling.index, 'Weekly volatility (%)': rolling.values}), {
                'height': 260, 'mark': {'type': 'line', 'color': '#1674b8'},
                'encoding': {'x': {'field': 'Week ending', 'type': 'temporal'},
                             'y': {'field': 'Weekly volatility (%)', 'type': 'quantitative', 'scale': {'zero': True}},
                             'tooltip': [{'field': 'Week ending', 'type': 'temporal'}, {'field': 'Weekly volatility (%)', 'type': 'quantitative', 'format': '.2f'}]},
            }, use_container_width=True)
            st.caption('Each point is the sample standard deviation of the latest 26 observed weekly returns. Higher values mean larger recent weekly swings; this is not a volatility forecast.')
        else:
            st.info('At least 26 weekly observations are needed for this chart.')
        stats_export = stats.assign(Ticker=distribution_ticker, Data_source=source_label)
        st.download_button('Download this stock’s statistics', stats_export.to_csv(index=False).encode('utf-8-sig'),
                           file_name=f'statistics_{distribution_ticker}.csv', mime='text/csv')
    with distribution_tab:
        histogram, density, ecdf, density_status = weekly_return_distribution(stock_returns)
        st.caption(f'{names[distribution_ticker]} ({distribution_ticker}) · {len(stock_returns)} weekly observations · return weeks {weekly.index.min().date()} to {weekly.index.max().date()}. Returns are shown in percent.')
        pdf_column, cdf_column = st.columns(2)
        with pdf_column:
            st.markdown('**Estimated probability density (PDF)**')
            if density_status == 'constant':
                st.info(f'All weekly returns are effectively equal to {stock_returns[0]:.4%}. This sample has a point mass, so a smooth probability density is not estimated.')
            else:
                histogram_spec = {
                    'data': {'values': histogram.to_dict('records')},
                    'mark': {'type': 'bar', 'color': '#1674b8', 'opacity': .3},
                    'encoding': {
                        'x': {'field': 'Lower return (%)', 'type': 'quantitative', 'title': 'Weekly return (%)', 'bin': 'binned'},
                        'x2': {'field': 'Upper return (%)'},
                        'y': {'field': 'Density', 'type': 'quantitative', 'title': 'Probability density', 'scale': {'zero': True}},
                        'tooltip': [{'field': 'Lower return (%)', 'type': 'quantitative', 'format': '.2f'},
                                    {'field': 'Upper return (%)', 'type': 'quantitative', 'format': '.2f'},
                                    {'field': 'Density', 'type': 'quantitative', 'format': '.4f'}],
                    },
                }
                layers = [histogram_spec]
                if not density.empty:
                    layers.append({
                        'data': {'values': density.to_dict('records')},
                        'mark': {'type': 'line', 'color': '#1674b8', 'strokeWidth': 2.5},
                        'encoding': {
                            'x': {'field': 'Weekly return (%)', 'type': 'quantitative', 'title': 'Weekly return (%)'},
                            'y': {'field': 'Density', 'type': 'quantitative', 'title': 'Probability density'},
                            'tooltip': [{'field': 'Weekly return (%)', 'type': 'quantitative', 'format': '.2f'},
                                        {'field': 'Density', 'type': 'quantitative', 'format': '.4f'}],
                        },
                    })
                st.vega_lite_chart(spec={'height': 280, 'layer': layers}, use_container_width=True)
                if density_status == 'histogram_only':
                    st.caption('A smooth density could not be estimated reliably; the empirical density histogram is shown.')
            st.caption('Bars show a density histogram; the smooth line is a Gaussian kernel density estimate. Area over a return interval represents estimated probability. Curve height itself is not a probability, and the shape need not be a bell curve.')
        with cdf_column:
            st.markdown('**Empirical CDF of weekly returns**')
            st.vega_lite_chart(ecdf, {
                'height': 280,
                'mark': {'type': 'line', 'interpolate': 'step-after', 'color': '#d99518', 'strokeWidth': 2.5},
                'encoding': {
                    'x': {'field': 'Weekly return (%)', 'type': 'quantitative', 'title': 'Weekly return (%)'},
                    'y': {'field': 'Cumulative probability', 'type': 'quantitative',
                          'title': 'Share of observed weeks', 'scale': {'domain': [0, 1]}, 'axis': {'format': '.0%'}},
                    'tooltip': [{'field': 'Weekly return (%)', 'type': 'quantitative', 'format': '.2f'},
                                {'field': 'Cumulative probability', 'type': 'quantitative', 'format': '.1%'}],
                },
            }, use_container_width=True)
            threshold = st.number_input('Weekly return threshold (%)', value=0.0, step=.5,
                                        key='weekly_cdf_threshold')
            at_or_below = int(np.count_nonzero(stock_returns*100 <= threshold))
            st.caption(f'{at_or_below} of {len(stock_returns)} observed weeks ({at_or_below/len(stock_returns):.1%}) had a return at or below {threshold:.2f}%. At 0%, this includes both negative and zero-return weeks.')
        st.caption('These graphs describe individual observed weekly returns, not the sampling distribution of a mean. The empirical CDF uses actual observation counts; the density is an estimate. Neither graph gives a guaranteed probability for future returns.')

    with downside:
        st.markdown('**One-week Value-at-Risk (VaR)**')
        st.write('VaR is a loss threshold at a chosen confidence level. Losses can exceed it; it is not a maximum possible loss.')
        var = weekly_var(stock_returns, position_amount)
        var_display = var.rename(columns={'VaR amount': f'VaR amount ({currency})'})
        st.dataframe(var_display, hide_index=True, width='stretch', column_config={
            c: st.column_config.NumberColumn(format='%.2f') for c in var_display.columns if c not in ('Confidence', 'Method')})
        st.caption(f'Currency estimates use this stock’s {currency} {position_amount:,.2f} allocation. They do not use your whole capital and must not be summed to obtain portfolio VaR.')
        q05 = float(var.iloc[0]['Lower-tail return (%)'])
        if q05 < 0:
            st.info(f'At 95% confidence, the historical one-week loss threshold is {-q05:.2f}% of this position. The lower 5% tail begins around a {q05:.2f}% weekly return; exact observed counts can differ because quantiles are interpolated.')
        else:
            st.info(f'The historical 5th-percentile return is {q05:.2f}%. This produces a non-positive loss VaR, not a guarantee against losses.')
        st.caption(f'Tail sample size: 5% of {len(series)} ≈ {len(series)*.05:.1f} weeks; 1% ≈ {len(series)*.01:.1f} weeks. The 99% estimate is particularly uncertain with a short history.')
        with st.expander('Historical versus Normal VaR — calculation details'):
            st.write('Historical VaR uses the sample’s lower 5% and 1% return quantiles with linear interpolation (R type 7). Normal VaR uses mean + SD × the corresponding Normal quantile. VaR percentage = negative return cutoff; VaR amount = that loss fraction × the allocated amount. Negative VaR values are retained and indicate a positive return cutoff.')
            st.write('Normal VaR is a comparison based on a distributional assumption. The Q–Q plot helps inspect that assumption; neither method guarantees future coverage. All estimates use the same history used for stock selection.')
        st.markdown('**Declines from a previous peak**')
        drawdowns = drawdown_history(series)
        max_drawdown = -float(drawdowns['Drawdown (%)'].min())
        st.write(f'**Maximum historical drawdown: {max_drawdown:.2f}%**')
        st.vega_lite_chart(drawdowns, {
            'height': 260, 'mark': {'type': 'area', 'color': '#cb5454', 'opacity': .65},
            'encoding': {'x': {'field': 'Week ending', 'type': 'temporal'},
                         'y': {'field': 'Drawdown (%)', 'type': 'quantitative', 'scale': {'zero': True}},
                         'tooltip': [{'field': 'Week ending', 'type': 'temporal'}, {'field': 'Drawdown (%)', 'type': 'quantitative', 'format': '.2f'}]},
        }, use_container_width=True)
        st.caption('Drawdown compounds weekly returns from a starting value of 1, including the starting baseline. Zero means a sample high; −20% means 20% below the prior sample peak. This is a multiweek peak-to-trough decline, different from one-week VaR. Intraweek declines are not captured.')
        st.download_button('Download this stock’s VaR table', var_display.assign(Ticker=distribution_ticker, Data_source=source_label).to_csv(index=False).encode('utf-8-sig'),
                           file_name=f'weekly_var_{distribution_ticker}.csv', mime='text/csv')
    with diagnostics:
        st.markdown('**Normal Q–Q plot**')
        st.write('Points near the reference line suggest a similar shape to a Normal distribution. Large departures at the ends indicate a mismatch in the tails.')
        if np.ptp(stock_returns) <= 1e-12:
            st.info('All returns are effectively equal. A Normal shape comparison is not meaningful for this sample.')
        else:
            qq = normal_qq(stock_returns)
            x_encoding = {'field': 'Theoretical Normal quantile', 'type': 'quantitative'}
            st.vega_lite_chart(qq, {
                'height': 330,
                'layer': [
                    {'mark': {'type': 'point', 'filled': True, 'size': 35, 'color': '#1674b8'},
                     'encoding': {'x': x_encoding, 'y': {'field': 'Observed weekly return (%)', 'type': 'quantitative', 'title': 'Weekly return quantiles (%)'},
                                  'tooltip': [{'field': 'Theoretical Normal quantile', 'type': 'quantitative', 'format': '.2f'}, {'field': 'Observed weekly return (%)', 'type': 'quantitative', 'format': '.2f'}]}},
                    {'mark': {'type': 'line', 'color': '#cb5454', 'strokeDash': [6, 4]},
                     'encoding': {'x': x_encoding, 'y': {'field': 'Reference line (%)', 'type': 'quantitative', 'title': 'Weekly return quantiles (%)'}}},
                ],
            }, use_container_width=True)
            st.caption('Horizontal values are standard Normal quantiles at (i − 0.5)/n. Vertical values are sorted observed returns in percent. The reference line passes through the sample and theoretical 25th and 75th percentiles; it is not a forecast or a regression of returns over time.')
        st.write('A lower-left tail below the line suggests more extreme losses than the reference Normal shape; an upper-right tail above it suggests more extreme gains. A roughly straight plot does not prove normality.')
    with diversification:
        st.markdown('**How your selected stocks moved together**')
        st.caption('This view includes every selected stock and does not change when you inspect another stock.')
        corr = stock_correlations(weekly[chosen_tickers])
        corr.index.name = 'Stock A'
        corr.columns.name = 'Stock B'
        heatmap = corr.stack(future_stack=True).rename('Correlation').reset_index()
        chart_size = max(320, min(640, 30*len(chosen_tickers)))
        st.vega_lite_chart(heatmap, {
            'height': chart_size,
            'layer': [
                {'mark': 'rect', 'encoding': {
                    'x': {'field': 'Stock B', 'type': 'ordinal', 'sort': chosen_tickers, 'axis': {'labelAngle': -45}},
                    'y': {'field': 'Stock A', 'type': 'ordinal', 'sort': chosen_tickers},
                    'color': {'field': 'Correlation', 'type': 'quantitative', 'scale': {'domain': [-1, 1], 'scheme': 'redblue', 'domainMid': 0}},
                    'tooltip': [{'field': 'Stock A'}, {'field': 'Stock B'}, {'field': 'Correlation', 'type': 'quantitative', 'format': '.2f'}]}},
            ] + ([{'mark': {'type': 'text', 'color': '#20252c', 'fontSize': 12}, 'encoding': {
                'x': {'field': 'Stock B', 'type': 'ordinal', 'sort': chosen_tickers},
                'y': {'field': 'Stock A', 'type': 'ordinal', 'sort': chosen_tickers},
                'text': {'field': 'Correlation', 'type': 'quantitative', 'format': '.2f'},
                'color': {'condition': {'test': 'abs(datum.Correlation) > 0.5', 'value': 'white'}, 'value': '#20252c'}}}] if len(chosen_tickers) <= 10 else []),
        }, use_container_width=True)
        st.write('Near +1: stocks tended to move together. Near 0: weak linear co-movement. Near −1: they tended to move in opposite directions. Lower correlations can support diversification, but do not guarantee lower losses.')
        st.caption('Pearson correlations use aligned weekly returns. Blank cells mean correlation is undefined for a constant series. Cash is excluded because its modeled return is constant. Historical correlations can change.')
        with st.expander('Company names and exact correlation table'):
            st.dataframe(pd.DataFrame({'Ticker': chosen_tickers, 'Company': [names[t] for t in chosen_tickers]}), hide_index=True, width='stretch')
            st.dataframe(corr, width='stretch')
    st.caption('All views describe individual stocks using the app’s stored or synthetic history. They do not change the optimizer or estimate the combined portfolio’s VaR. Historical summaries are not forecasts.')
