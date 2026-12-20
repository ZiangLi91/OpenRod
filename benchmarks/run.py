import csv

import numpy as np

from openrod import example, simulate

with open("convergence.csv", "w") as f:
    w = csv.writer(f)
    w.writerow(
        "kind n dt max_speed max_tension max_curvature final_x final_y payout max_abs_balance_J peak_work_J".split()
    )
    for name in ["lure", "fixed"]:
        for n, dt in [
            (16, 0.0005),
            (16, 0.00025),
            (16, 0.000125),
            (32, 0.00025),
            (64, 0.00025),
            (64, 0.000125),
            (128, 0.00025),
        ]:
            a, q = simulate(*example(name, n), dt=dt)
            row = [
                name,
                n,
                dt,
                *a.max(0)[5:7],
                a[:, 8].max(),
                *a[-1, 3:5],
                a[-1, 7],
                abs(a[:, -1]).max(),
                abs(a[:, 9]).max(),
            ]
            w.writerow(row)
            print(name, n, dt, np.round(row[3:], 7), flush=True)
            if n == 32:
                np.savetxt(
                    name + ".csv",
                    a,
                    delimiter=",",
                    header="time,tipX,tipY,payloadX,payloadY,speed,tension,payout,max_abs_curvature,work,damping_loss,balance_error",
                    comments="",
                )
                np.savez_compressed(name + ".npz", t=a[:, 0], q=q)
