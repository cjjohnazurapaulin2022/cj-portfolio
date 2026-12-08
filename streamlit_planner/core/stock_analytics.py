"""Historical weekly analytics. No selection, allocation or forecasts are changed."""
import numpy as np
import pandas as pd
from scipy.stats import norm, skew, kurtosis


def valid_returns(values):
    x = np.asarray(values, dtype=float)
    if x.ndim != 1 or len(x) < 2 or not np.isfinite(x).all() or (x < -1).any():
        raise ValueError('Use at least two finite weekly simple returns, none below -100%.')
    return x


def descriptive_statistics(values):
    x = valid_returns(values)
    sd = float(x.std(ddof=1))
    varying = np.ptp(x) > 1e-12
    growth = float(np.prod(1 + x))
    return pd.DataFrame([
        ('Weekly observations', float(len(x)), 'count'),
        ('Average weekly return', float(x.mean())*100, '%'),
        ('Median weekly return', float(np.median(x))*100, '%'),
        ('Weekly volatility (sample SD)', sd*100, '%'),
        ('Weekly mean absolute deviation', float(np.mean(np.abs(x-x.mean())))*100, '%'),
        ('Worst week', float(x.min())*100, '%'),
        ('Best week', float(x.max())*100, '%'),
        ('Skewness', float(skew(x, bias=False)) if varying and len(x) >= 3 else np.nan, 'ratio'),
        ('Excess kurtosis', float(kurtosis(x, fisher=True, bias=False)) if varying and len(x) >= 4 else np.nan, 'ratio'),
        ('Growth of 1 over sample', growth, 'multiple'),
        ('Compound annual growth (52 weeks/year)', (growth**(52/len(x))-1)*100, '%'),
        ('Annualized arithmetic mean (52 × weekly mean)', float(x.mean())*52*100, '%'),
        ('Annualized volatility (√52 × weekly SD)', sd*np.sqrt(52)*100, '%'),
        ('Annualized mean / volatility', float(x.mean())*np.sqrt(52)/sd if varying else np.nan, 'ratio'),
    ], columns=['Statistic', 'Value', 'Unit'])


def weekly_var(values, position_amount):
    """Loss-sign VaR = negative lower return quantile; never silently floored at zero.

    Historical quantiles use NumPy linear interpolation (R type 7).
    Currency exposure is the selected stock's allocated amount, not full capital.
    """
    x = valid_returns(values)
    if not np.isfinite(position_amount) or position_amount < 0:
        raise ValueError('Position amount must be finite and nonnegative.')
    rows = []
    for alpha in (.05, .01):
        historical = float(np.quantile(x, alpha, method='linear'))
        normal = float(x.mean() + x.std(ddof=1)*norm.ppf(alpha))
        for method, q in [('Historical', historical), ('Normal assumption', normal)]:
            rows.append({'Confidence': f'{1-alpha:.0%}', 'Method': method,
                         'Lower-tail return (%)': q*100, 'VaR (%)': -q*100,
                         'VaR amount': -q*position_amount})
    return pd.DataFrame(rows)


def normal_qq(values):
    """Normal quantiles at (i-.5)/n and a line through sample/theory quartiles."""
    x = valid_returns(values)*100
    z = norm.ppf((np.arange(1, len(x)+1)-.5)/len(x))
    q25, q75 = np.quantile(x, [.25, .75], method='linear')
    slope = (q75-q25)/(norm.ppf(.75)-norm.ppf(.25))
    intercept = q25-slope*norm.ppf(.25)
    return pd.DataFrame({'Theoretical Normal quantile': z,
                         'Observed weekly return (%)': np.sort(x),
                         'Reference line (%)': intercept+slope*z})


def drawdown_history(returns):
    x = valid_returns(returns)
    if not isinstance(returns, pd.Series) or not isinstance(returns.index, pd.DatetimeIndex):
        raise ValueError('Drawdown history requires dated weekly returns.')
    baseline = returns.index.min()-pd.Timedelta(days=7)
    wealth = pd.Series(np.r_[1., np.cumprod(1+x)],
                       index=pd.DatetimeIndex([baseline]).append(returns.index))
    return pd.DataFrame({'Week ending': wealth.index,
                         'Drawdown (%)': 100*(wealth/wealth.cummax()-1)})


def stock_correlations(weekly):
    if not isinstance(weekly, pd.DataFrame) or weekly.shape[1] < 2:
        raise ValueError('Use at least two aligned weekly stock series.')
    for column in weekly:
        valid_returns(weekly[column])
    # Constant series have undefined correlations; preserve NaN, never replace by 0.
    return weekly.corr()
