# Variable Dictionary

This file lists the variables used in SECSTAT, with the unit, the range we expect, and how each one should affect response time. The data is simulated, so the ranges describe a made-up server and not real measurements. Variable names are the same as in `docs/API_CONTRACT.md`.

| Variable | Role | Unit | Range |
|---|---|---|---|
| Packet_Rate | Predictor | packets/second | 0 to 50,000 |
| Bandwidth | Predictor | % | 0 to 100 |
| Active_Connections | Predictor | count | 0 to 5,000 |
| CPU_Usage | Predictor | % | 0 to 100 |
| Response_Time | Outcome | ms | 0 to 5,000 |
| Traffic_Level | Group | category | Normal, Elevated, DDoS-like |

The upper limits were chosen to be well above normal traffic so that the DDoS-like scenario fits inside the range. Response_Time is capped at 5,000 ms because a server taking longer than 5 seconds is effectively down.

## Packet_Rate

The number of packets reaching the server each second. More packets should mean a slower response, which is what H1 tests. The effect is probably not a straight line: at low rates the server copes easily, and near its capacity the response time grows quickly. This is the reason for the polynomial terms in H3.

## Bandwidth

The share of the available network bandwidth that is in use (0 to 100%). We expect a positive effect, a bit stronger when bandwidth is close to full.

## Active_Connections

How many connections are open at the same time. We expect a positive effect, with a mild curve at most.

## CPU_Usage

The share of the server CPU that is in use (0 to 100%). We expect a positive effect that gets much steeper once CPU usage goes above about 80%.

## Response_Time

How long the server takes to answer a request, in milliseconds. This is the variable we predict. We expect it to be right-skewed, since a few very slow responses will pull the tail to the right.

For the predictor page, the predicted value is grouped into a load level: low (under 200 ms), moderate (200 to 500 ms), high (500 to 1000 ms) and critical (1000 ms or more).

## Traffic_Level

A label based on the packet rate: Normal, Elevated or DDoS-like. It is not used as a predictor in the regression models. We only use it to compare mean response time between the three groups with one-way ANOVA and Tukey HSD (H4).

## Relationships between variables

Packet_Rate, Bandwidth, Active_Connections and CPU_Usage should be positively correlated with each other, because more traffic pushes all of them up. For this reason we need to check multicollinearity in the multiple regression models.

## Data source

All values come from the seeded simulator, so the results can be reproduced.
