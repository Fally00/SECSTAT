# Research Proposal

## Title

The Effect of DDoS-like Traffic Increases on Server Response Time: A Regression Analysis on Simulated Data

## Problem and research question

A DDoS attack overloads a server with far more traffic than normal, which makes the server slower. It is not clear how much each traffic measure (packet rate, bandwidth, active connections and CPU usage) contributes to this slowdown, or whether the relationship is a straight line or a curve.

The research question is: How do abnormal increases in network traffic affect server response time, and can multiple and polynomial regression models explain and predict this effect?

## Objectives

- Measure the effect of Packet_Rate on Response_Time while the other variables are held constant (H1).
- Test whether the regression model explains a significant part of the variation in Response_Time (H2).
- Test whether polynomial terms improve the model over the linear model (H3).
- Compare mean Response_Time across traffic levels (H4).
- Predict Response_Time for given traffic conditions, with prediction intervals.

## Scope and limitations

- The study uses synthetic data from a seeded simulator, so the results describe a simulated server and not real attack measurements.
- SECSTAT is a research and learning project. It is not an intrusion detection system, a DDoS tool or a production service.

## Method

Synthetic observations are generated for normal, elevated and DDoS-like traffic. Multiple and polynomial regression models are fitted and compared, and one-way ANOVA with Tukey HSD supports the comparison across traffic levels. Details are in `METHODOLOGY.md`, and the variables are defined in `VARIABLE_DICTIONARY.md`.
