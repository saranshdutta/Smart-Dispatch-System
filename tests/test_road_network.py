import pytest

from utils.road_network import RoadNetwork


class TestRoadNetwork:
    def test_is_deterministic_for_a_seed(self):
        a, b = RoadNetwork(seed=5), RoadNetwork(seed=5)
        assert a.edges == b.edges

    def test_different_seeds_close_different_streets(self):
        assert RoadNetwork(seed=1).edges != RoadNetwork(seed=2).edges

    @pytest.mark.parametrize("seed", [0, 1, 2, 3, 4])
    def test_city_is_always_connected(self, seed):
        net = RoadNetwork(rows=12, cols=12, seed=seed, closure_rate=0.4)
        dist = net.distances_from(0)
        assert all(d < (1 << 59) for d in dist)

    def test_some_streets_are_closed(self):
        net = RoadNetwork(seed=3)
        full = 2 * net.rows * net.cols - net.rows - net.cols
        assert len(net.edges) < full

    def test_no_closures_gives_a_full_grid(self):
        net = RoadNetwork(rows=5, cols=6, closure_rate=0.0)
        assert len(net.edges) == 2 * 5 * 6 - 5 - 6

    def test_distance_is_symmetric(self):
        net = RoadNetwork(seed=7)
        a, b = 3, 200
        assert net.distances_from(a)[b] == net.distances_from(b)[a]

    def test_distance_to_self_is_zero(self):
        assert RoadNetwork().distances_from(10)[10] == 0

    def test_triangle_inequality(self):
        net = RoadNetwork(seed=2)
        a, b, c = 0, 100, 300
        assert net.distances_from(a)[c] <= net.distances_from(a)[b] + net.distances_from(b)[c]

    def test_path_length_matches_distance(self):
        net = RoadNetwork(seed=4)
        src, dst = 5, 250
        route = net.path(src, dst)
        lengths = {(a, b): w for a, b, w in net.edges}
        lengths.update({(b, a): w for a, b, w in net.edges})
        assert route[0] == src and route[-1] == dst
        assert sum(lengths[(route[i], route[i + 1])] for i in range(len(route) - 1)) == \
            net.distances_from(src)[dst]

    def test_road_is_never_shorter_than_straight_line(self):
        from utils.distance import haversine_micro_km

        net = RoadNetwork(seed=9)
        for a, b in [(0, 323), (10, 200), (55, 120)]:
            straight = haversine_micro_km(*net.nodes[a], *net.nodes[b])
            road = net.cost_micro_km(net.nodes[a], net.nodes[b])
            assert road >= straight * 0.999  # metre rounding can shave a hair

    def test_nearest_node_of_a_node_is_itself(self):
        net = RoadNetwork()
        for n in (0, 17, 100, 323):
            assert net.nearest_node(*net.nodes[n]) == n

    def test_too_small_grid_is_rejected(self):
        with pytest.raises(ValueError):
            RoadNetwork(rows=1, cols=5)
